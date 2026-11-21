#pragma once

#include <stdint.h>

namespace operator_input {

enum class KnobSignal : uint8_t { None, Idle, Open };
enum class Told : uint8_t { Unknown, Idle, Open };
enum class PendingOwner : uint8_t { None, Button, Knob };
enum class Kind : uint8_t { None, IgnitionOn, Stop, Start, ThrottleOpen, ThrottleIdle };

struct Settings {
  uint16_t knob_valid_min_us = 700;
  uint16_t knob_valid_max_us = 2300;
  uint16_t knob_idle_below_us = 1100;
  uint32_t knob_timeout_ms = 100;
  uint16_t resend_step_us = 10;
  uint32_t resend_every_ms = 100;
};

struct State {
  bool seen_ignition_button = true;
  bool seen_starter_button = true;
  bool armed = false;
  Told told = Told::Unknown;
  uint16_t sent_width_us = 0;
  uint32_t sent_at_ms = 0;
};

struct Input {
  uint32_t now_ms = 0;
  bool enabled = false;
  bool alive = false;
  bool ignition_button = false;
  bool starter_button = false;
  KnobSignal knob = KnobSignal::None;
  uint16_t knob_width_us = 0;
  bool edge_ignition = false;
  PendingOwner pending = PendingOwner::None;
  bool knob_unconfirmed = false;
};

struct Decision {
  Kind kind = Kind::None;
  uint16_t width_us = 0;
};

KnobSignal classify_knob(bool pulse_seen, uint16_t width_us, uint32_t pulse_age_ms,
                         const Settings& settings);

Decision step(State& state, const Settings& settings, const Input& input);

const char* knob_text(KnobSignal knob);
const char* told_text(Told told);

}
