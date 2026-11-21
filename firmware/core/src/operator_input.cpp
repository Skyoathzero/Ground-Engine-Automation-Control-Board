#include "operator_input.h"

namespace operator_input {

namespace {

uint16_t width_distance(uint16_t first, uint16_t second) {
  return first > second ? first - second : second - first;
}

}

KnobSignal classify_knob(bool pulse_seen, uint16_t width_us, uint32_t pulse_age_ms,
                         const Settings& settings) {
  if (!pulse_seen || pulse_age_ms > settings.knob_timeout_ms) return KnobSignal::None;
  if (width_us < settings.knob_valid_min_us || width_us > settings.knob_valid_max_us) {
    return KnobSignal::None;
  }
  return width_us < settings.knob_idle_below_us ? KnobSignal::Idle : KnobSignal::Open;
}

Decision step(State& state, const Settings& settings, const Input& input) {
  const bool can = input.enabled && input.alive;
  const bool press_ignition =
      input.enabled && input.ignition_button && !state.seen_ignition_button;
  const bool press_starter = input.enabled && input.starter_button && !state.seen_starter_button;

  const bool armed1 = (!input.enabled || !input.alive || input.knob == KnobSignal::None)
                          ? false
                          : (input.knob == KnobSignal::Idle ? true : state.armed);
  const Told told1 = (!can || input.knob_unconfirmed) ? Told::Unknown : state.told;

  const bool want_open = input.knob == KnobSignal::Open && armed1;
  const bool spaced = (input.now_ms - state.sent_at_ms) >= settings.resend_every_ms;
  const bool moved =
      width_distance(input.knob_width_us, state.sent_width_us) >= settings.resend_step_us;
  const bool open_due = want_open && input.pending == PendingOwner::None && spaced &&
                        (told1 != Told::Open || moved);
  const bool idle_due =
      !want_open && input.pending != PendingOwner::Button && told1 != Told::Idle;
  const Kind knob_kind =
      !can ? Kind::None
           : (open_due ? Kind::ThrottleOpen : (idle_due ? Kind::ThrottleIdle : Kind::None));
  const Kind ignition_kind = input.edge_ignition ? Kind::Stop : Kind::IgnitionOn;
  const Kind kind = (can && press_ignition)
                        ? ignition_kind
                        : ((can && press_starter) ? Kind::Start : knob_kind);

  state.seen_ignition_button = input.enabled ? input.ignition_button : true;
  state.seen_starter_button = input.enabled ? input.starter_button : true;
  state.armed = kind == Kind::Stop ? false : armed1;
  const bool replaced_knob_command = (kind == Kind::Start || kind == Kind::IgnitionOn) &&
                                     input.pending == PendingOwner::Knob;
  if (kind == Kind::ThrottleOpen) {
    state.told = Told::Open;
  } else if (kind == Kind::ThrottleIdle) {
    state.told = Told::Idle;
  } else if (kind == Kind::Stop || replaced_knob_command) {
    state.told = Told::Unknown;
  } else {
    state.told = told1;
  }

  Decision decision;
  decision.kind = kind;
  if (kind == Kind::ThrottleOpen) {
    decision.width_us = input.knob_width_us;
    state.sent_width_us = input.knob_width_us;
    state.sent_at_ms = input.now_ms;
  }
  return decision;
}

const char* knob_text(KnobSignal knob) {
  switch (knob) {
    case KnobSignal::None: return "none";
    case KnobSignal::Idle: return "idle";
    case KnobSignal::Open: return "open";
  }
  return "?";
}

const char* told_text(Told told) {
  switch (told) {
    case Told::Unknown: return "unknown";
    case Told::Idle: return "idle";
    case Told::Open: return "open";
  }
  return "?";
}

}
