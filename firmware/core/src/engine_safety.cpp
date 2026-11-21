#include "engine_safety.h"

namespace engine {

namespace {

Owner owner_of(Source source) {
  return source == Source::Local ? Owner::Local : Owner::Remote;
}

uint16_t clamp_throttle(uint16_t requested_us, const Limits& limits) {
  if (requested_us < limits.throttle_idle_us) return limits.throttle_idle_us;
  if (requested_us > limits.throttle_max_us) return limits.throttle_max_us;
  return requested_us;
}

Verdict judge(const Command& command, bool remote_ok, RpmBand band, bool ignition_after_command,
              const State& state, bool turning, bool rested, const Limits& limits, bool wants_open) {
  switch (command.kind) {
    case CommandKind::IgnitionOn:
      if (!remote_ok) return Verdict::RefusedLinkDown;
      if (band == RpmBand::HardOverspeed) return Verdict::RefusedHardOverspeed;
      return Verdict::Accepted;
    case CommandKind::Start:
      if (!ignition_after_command) return Verdict::RefusedIgnitionOff;
      if (state.starter != StarterState::Off) return Verdict::RefusedStarterBusy;
      if (turning) return Verdict::RefusedEngineTurning;
      if (!rested) return Verdict::RefusedResting;
      if (state.locked || state.attempts >= limits.max_attempts) return Verdict::RefusedLocked;
      if (!remote_ok) return Verdict::RefusedLinkDown;
      return Verdict::Accepted;
    case CommandKind::JogOn:
      if (command.source != Source::Local) return Verdict::RefusedRemoteJog;
      if (state.starter != StarterState::Off) return Verdict::RefusedStarterBusy;
      if (turning) return Verdict::RefusedEngineTurning;
      return Verdict::Accepted;
    case CommandKind::ThrottleSet:
      if (!wants_open) return Verdict::Accepted;
      if (state.latch) return Verdict::RefusedLatched;
      if (!remote_ok) return Verdict::RefusedLinkDown;
      return Verdict::Accepted;
    case CommandKind::None:
    case CommandKind::IgnitionOff:
    case CommandKind::Stop:
    case CommandKind::JogOff:
    case CommandKind::ThrottleIdle:
    case CommandKind::StartRelease:
      return Verdict::Accepted;
  }
  return Verdict::RefusedUnknown;
}

}

RpmBand classify_rpm(uint32_t rpm, const Limits& limits) {
  if (rpm >= limits.hard_overspeed_rpm) return RpmBand::HardOverspeed;
  if (rpm >= limits.soft_overspeed_rpm) return RpmBand::SoftOverspeed;
  if (rpm >= limits.caught_rpm) return RpmBand::Caught;
  if (rpm > 0) return RpmBand::Turning;
  return RpmBand::Zero;
}

Decision step(State& state, const Limits& limits, const Input& input) {
  const Command& command = input.command;
  const uint32_t now_ms = input.now_ms;

  if (input.heartbeat) {
    state.heard_ever = true;
    state.last_heard_ms = now_ms;
  }
  const bool link_lost =
      !state.heard_ever || (now_ms - state.last_heard_ms) >= limits.link_timeout_ms;
  const bool remote_ok = command.source == Source::Local || !link_lost;

  const RpmBand band = classify_rpm(input.rpm, limits);
  const bool turning = band != RpmBand::Zero;
  const bool running = band == RpmBand::Caught || band == RpmBand::SoftOverspeed ||
                       band == RpmBand::HardOverspeed;
  const bool overspeed = band == RpmBand::SoftOverspeed || band == RpmBand::HardOverspeed;

  const uint32_t since_starter_ended_ms = now_ms - state.starter_ended_ms;
  const bool rested = !state.starter_ended_ever || since_starter_ended_ms >= limits.rest_ms;

  const bool stop = command.kind == CommandKind::Stop;
  const bool ignition_on_ok =
      command.kind == CommandKind::IgnitionOn && remote_ok && band != RpmBand::HardOverspeed;
  const bool ignition_off = command.kind == CommandKind::IgnitionOff;
  const bool ignition1 = (stop || ignition_off) ? false : (ignition_on_ok ? true : state.ignition);
  const Owner owner1 = (stop || ignition_off)
                           ? Owner::None
                           : (ignition_on_ok ? owner_of(command.source) : state.ignition_owner);

  const bool start_ok = command.kind == CommandKind::Start && ignition1 &&
                        state.starter == StarterState::Off && !turning && rested &&
                        !state.locked && state.attempts < limits.max_attempts && remote_ok;
  const bool jog_ok = command.kind == CommandKind::JogOn && command.source == Source::Local &&
                      state.starter == StarterState::Off && !turning;
  const bool began = start_ok || jog_ok;

  StarterState starter1 = state.starter;
  if (stop) {
    starter1 = StarterState::Off;
  } else if (start_ok) {
    starter1 = StarterState::Crank;
  } else if (jog_ok) {
    starter1 = StarterState::Jog;
  } else if (command.kind == CommandKind::JogOff && state.starter == StarterState::Jog) {
    starter1 = StarterState::Off;
  } else if (command.kind == CommandKind::StartRelease && state.starter == StarterState::Crank) {
    starter1 = StarterState::Off;
  }
  const uint32_t on_since1 = began ? now_ms : state.starter_on_since_ms;

  const bool lost_signal = state.ran && !turning;
  const bool link_kill = owner1 == Owner::Remote && link_lost;
  const bool kill = band == RpmBand::HardOverspeed || lost_signal || link_kill;
  const bool ignition2 = ignition1 && !kill;
  const Owner owner2 = ignition2 ? owner1 : Owner::None;

  const bool timed_out =
      starter1 != StarterState::Off && (now_ms - on_since1) >= limits.crank_limit_ms;
  const bool crank_ends = starter1 == StarterState::Crank && (running || timed_out || !ignition2);
  const bool jog_ends = starter1 == StarterState::Jog && (running || timed_out);
  const StarterState starter2 = (crank_ends || jog_ends) ? StarterState::Off : starter1;

  const bool ended_crank =
      (state.starter == StarterState::Crank || starter1 == StarterState::Crank) &&
      starter2 == StarterState::Off;
  const bool ended_starter =
      (state.starter != StarterState::Off || starter1 != StarterState::Off) &&
      starter2 == StarterState::Off;
  const bool success = ended_crank && running;

  uint8_t attempts1 = state.attempts;
  if (success) {
    attempts1 = 0;
  } else if (ended_crank && attempts1 < limits.max_attempts) {
    attempts1 = static_cast<uint8_t>(attempts1 + 1);
  }
  const bool locked1 = state.locked || attempts1 >= limits.max_attempts;

  const bool wants_open =
      command.kind == CommandKind::ThrottleSet && command.throttle_us > limits.throttle_idle_us;
  const bool wants_idle = command.kind == CommandKind::ThrottleIdle ||
                          (command.kind == CommandKind::ThrottleSet && !wants_open);
  const bool throttle_open_ok = wants_open && !state.latch && remote_ok && !stop;
  const bool latch1 = wants_idle ? false : state.latch;

  bool open1 = state.throttle_open;
  uint16_t open_us1 = state.throttle_open_us;
  Owner throttle_owner1 = state.throttle_owner;
  if (stop || wants_idle) {
    open1 = false;
  } else if (throttle_open_ok) {
    open1 = true;
    open_us1 = clamp_throttle(command.throttle_us, limits);
    throttle_owner1 = owner_of(command.source);
  }
  if (!open1) throttle_owner1 = Owner::None;

  const bool trip = input.button_pressed || overspeed || lost_signal;
  const bool throttle_link_idle = throttle_owner1 == Owner::Remote && link_lost;
  const bool force_idle = trip || throttle_link_idle;
  const bool open2 = open1 && !force_idle;
  const bool latch2 = latch1 || trip;
  const Owner throttle_owner2 = open2 ? throttle_owner1 : Owner::None;

  bool ran1 = state.ran;
  if (running) {
    ran1 = true;
  } else if (!turning) {
    ran1 = false;
  }

  Decision decision;
  decision.verdict = judge(command, remote_ok, band, ignition1, state, turning, rested, limits,
                           wants_open);
  decision.link_lost = link_lost;
  decision.band = band;

  uint16_t events = EventNone;
  if (start_ok) events |= EventCrankBegan;
  if (jog_ok) events |= EventJogBegan;
  if (timed_out && starter2 == StarterState::Off) events |= EventStarterTimedOut;
  if (success) events |= EventEngineCaught;
  if (ended_crank && !success) events |= EventCrankFailed;
  if (locked1 && !state.locked) events |= EventLocked;
  if (ignition1 && band == RpmBand::HardOverspeed) events |= EventKilledHardOverspeed;
  if (ignition1 && lost_signal) events |= EventKilledLostSignal;
  if (ignition1 && link_kill) events |= EventKilledLinkLost;
  if (open1 && throttle_link_idle) events |= EventThrottleIdledLinkLost;
  if (input.button_pressed && !state.latch) events |= EventTrippedButton;
  if (overspeed && !state.latch) events |= EventTrippedOverspeed;
  if (ignition2 != state.ignition) events |= EventIgnitionChanged;
  if (starter2 != state.starter) events |= EventStarterChanged;
  if (open2 != state.throttle_open || (open2 && open_us1 != state.throttle_open_us)) {
    events |= EventThrottleChanged;
  }
  if (latch2 != state.latch) events |= EventLatchChanged;
  decision.events = events;

  state.ignition = ignition2;
  state.ignition_owner = owner2;
  state.starter = starter2;
  state.starter_on_since_ms = on_since1;
  if (ended_starter) {
    state.starter_ended_ever = true;
    state.starter_ended_ms = now_ms;
  }
  state.attempts = attempts1;
  state.locked = locked1;
  state.throttle_open = open2;
  state.throttle_open_us = open_us1;
  state.throttle_owner = throttle_owner2;
  state.latch = latch2;
  state.ran = ran1;

  decision.ignition_on = state.ignition;
  decision.starter_on = state.starter != StarterState::Off;
  decision.throttle_us =
      state.throttle_open ? clamp_throttle(state.throttle_open_us, limits) : limits.throttle_idle_us;
  if (state.starter_ended_ever) {
    const uint32_t elapsed_ms = now_ms - state.starter_ended_ms;
    decision.rest_left_ms = elapsed_ms >= limits.rest_ms ? 0 : limits.rest_ms - elapsed_ms;
  }
  return decision;
}

const char* verdict_text(Verdict verdict) {
  switch (verdict) {
    case Verdict::Accepted: return "accepted";
    case Verdict::RefusedLinkDown: return "refused: link down";
    case Verdict::RefusedHardOverspeed: return "refused: overspeed";
    case Verdict::RefusedIgnitionOff: return "refused: ignition is off";
    case Verdict::RefusedStarterBusy: return "refused: starter already on";
    case Verdict::RefusedEngineTurning: return "refused: engine is turning";
    case Verdict::RefusedResting: return "refused: starter resting";
    case Verdict::RefusedLocked: return "refused: locked after failed tries, reset to clear";
    case Verdict::RefusedRemoteJog: return "refused: starter test is local only";
    case Verdict::RefusedLatched: return "refused: throttle latched, return it to idle first";
    case Verdict::RefusedFeatureOff: return "refused: feature is disabled on the edge";
    case Verdict::RefusedUnknown: return "refused: unknown command";
    case Verdict::RefusedJumperOff: return "refused: outputs are not enabled on the edge";
    case Verdict::RefusedNoRelayCheck: return "refused: send relay check first";
  }
  return "refused: unknown verdict";
}

const char* starter_text(StarterState starter) {
  switch (starter) {
    case StarterState::Off: return "off";
    case StarterState::Crank: return "crank";
    case StarterState::Jog: return "jog";
  }
  return "?";
}

const char* owner_text(Owner owner) {
  switch (owner) {
    case Owner::None: return "none";
    case Owner::Local: return "local";
    case Owner::Remote: return "remote";
  }
  return "?";
}

const char* band_text(RpmBand band) {
  switch (band) {
    case RpmBand::Zero: return "stopped";
    case RpmBand::Turning: return "turning";
    case RpmBand::Caught: return "running";
    case RpmBand::SoftOverspeed: return "overspeed";
    case RpmBand::HardOverspeed: return "hard-overspeed";
  }
  return "?";
}

}
