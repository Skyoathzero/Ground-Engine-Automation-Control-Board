#pragma once

#include <stdint.h>

namespace engine {

enum class Source : uint8_t { Local, Remote };

enum class Owner : uint8_t { None, Local, Remote };

enum class CommandKind : uint8_t {
  None,
  IgnitionOn,
  IgnitionOff,
  Start,
  Stop,
  JogOn,
  JogOff,
  ThrottleSet,
  ThrottleIdle,
  StartRelease,
};

enum class StarterState : uint8_t { Off, Crank, Jog };

enum class RpmBand : uint8_t { Zero, Turning, Caught, SoftOverspeed, HardOverspeed };

enum class Verdict : uint8_t {
  Accepted,
  RefusedLinkDown,
  RefusedHardOverspeed,
  RefusedIgnitionOff,
  RefusedStarterBusy,
  RefusedEngineTurning,
  RefusedResting,
  RefusedLocked,
  RefusedRemoteJog,
  RefusedLatched,
  RefusedFeatureOff,
  RefusedUnknown,
  RefusedJumperOff,
  RefusedNoRelayCheck,
};

enum Event : uint16_t {
  EventNone = 0,
  EventCrankBegan = 1 << 0,
  EventJogBegan = 1 << 1,
  EventStarterTimedOut = 1 << 2,
  EventEngineCaught = 1 << 3,
  EventCrankFailed = 1 << 4,
  EventLocked = 1 << 5,
  EventKilledHardOverspeed = 1 << 6,
  EventKilledLostSignal = 1 << 7,
  EventKilledLinkLost = 1 << 8,
  EventThrottleIdledLinkLost = 1 << 9,
  EventTrippedButton = 1 << 10,
  EventTrippedOverspeed = 1 << 11,
  EventIgnitionChanged = 1 << 12,
  EventStarterChanged = 1 << 13,
  EventThrottleChanged = 1 << 14,
  EventLatchChanged = 1 << 15,
};

struct Limits {
  uint32_t crank_limit_ms = 4000;
  uint32_t rest_ms = 15000;
  uint8_t max_attempts = 3;
  uint32_t link_timeout_ms = 1000;
  uint32_t caught_rpm = 1000;
  uint32_t soft_overspeed_rpm = 7000;
  uint32_t hard_overspeed_rpm = 8500;
  uint16_t throttle_idle_us = 1000;
  uint16_t throttle_max_us = 2000;
};

struct Command {
  CommandKind kind = CommandKind::None;
  Source source = Source::Local;
  uint16_t throttle_us = 0;
};

struct Input {
  uint32_t now_ms = 0;
  uint32_t rpm = 0;
  bool heartbeat = false;
  bool button_pressed = false;
  Command command;
};

struct State {
  bool ignition = false;
  Owner ignition_owner = Owner::None;
  StarterState starter = StarterState::Off;
  uint32_t starter_on_since_ms = 0;
  bool starter_ended_ever = false;
  uint32_t starter_ended_ms = 0;
  uint8_t attempts = 0;
  bool locked = false;
  bool heard_ever = false;
  uint32_t last_heard_ms = 0;
  bool throttle_open = false;
  uint16_t throttle_open_us = 0;
  Owner throttle_owner = Owner::None;
  bool latch = false;
  bool ran = false;
};

struct Decision {
  bool ignition_on = false;
  bool starter_on = false;
  uint16_t throttle_us = 0;
  Verdict verdict = Verdict::Accepted;
  uint16_t events = EventNone;
  bool link_lost = true;
  RpmBand band = RpmBand::Zero;
  uint32_t rest_left_ms = 0;
};

RpmBand classify_rpm(uint32_t rpm, const Limits& limits);

Decision step(State& state, const Limits& limits, const Input& input);

const char* verdict_text(Verdict verdict);

const char* starter_text(StarterState starter);

const char* owner_text(Owner owner);

const char* band_text(RpmBand band);

}
