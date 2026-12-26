#pragma once

#include <stdint.h>

namespace operator_input {

enum class KnobSignal : uint8_t { None, Idle, Open };
enum class Told : uint8_t { Unknown, Idle, Open };
enum class PendingOwner : uint8_t { None, Button, Knob, SwitchStop };
enum class Kind : uint8_t { None, IgnitionOn, Stop, Start, StartRelease, ThrottleOpen, ThrottleIdle };

struct Settings {
  uint16_t knob_valid_min_us = 700;
  uint16_t knob_valid_max_us = 2300;
  uint16_t knob_idle_below_us = 1010;
  uint32_t knob_timeout_ms = 100;
  uint16_t resend_step_us = 2;
  uint32_t resend_every_ms = 50;
};

struct KnobVoltage {
  uint16_t idle_below_mv = 150;
  uint16_t full_at_mv = 2200;
  uint16_t fault_from_mv = 2800;
};

struct KnobReading {
  bool present = false;
  uint16_t width_us = 0;
};

constexpr uint16_t kKnobIdleWidthUs = 1000;
constexpr uint16_t kKnobMidWidthUs = 1180;
constexpr uint16_t kKnobFullWidthUs = 2000;
constexpr uint16_t kKnobHighestReadingMv = 4095;
constexpr uint16_t kKnobFullLevelsMv[] = {1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800,
                                          1900, 2000, 2100, 2200, 2300, 2400, 2500, 2600};
constexpr uint16_t kKnobIdleBelowLowestUs = 1010;
constexpr uint16_t kKnobIdleBelowHighestUs = 1500;

constexpr KnobReading knob_reading(uint16_t millivolts, const KnobVoltage& voltage) {
  if (millivolts >= voltage.fault_from_mv) return {false, 0};
  if (millivolts < voltage.idle_below_mv) return {true, kKnobIdleWidthUs};
  if (millivolts >= voltage.full_at_mv) return {true, kKnobFullWidthUs};
  const uint32_t span_mv = static_cast<uint32_t>(voltage.full_at_mv - voltage.idle_below_mv);
  const uint32_t above_idle_mv = static_cast<uint32_t>(millivolts - voltage.idle_below_mv);
  const uint32_t mid_mv = span_mv / 2;
  const uint32_t low_span_us = static_cast<uint32_t>(kKnobMidWidthUs - kKnobIdleWidthUs);
  const uint32_t high_span_us = static_cast<uint32_t>(kKnobFullWidthUs - kKnobMidWidthUs);
  const uint32_t offset_us =
      above_idle_mv <= mid_mv
          ? above_idle_mv * low_span_us / mid_mv
          : low_span_us + (above_idle_mv - mid_mv) * high_span_us / (span_mv - mid_mv);
  return {true, static_cast<uint16_t>(kKnobIdleWidthUs + offset_us)};
}

constexpr bool knob_full_level_allowed(uint32_t full_at_mv) {
  for (const uint16_t level : kKnobFullLevelsMv) {
    if (level == full_at_mv) return true;
  }
  return false;
}

struct State {
  bool seen_starter_button = true;
  bool armed = false;
  Told told = Told::Unknown;
  bool ignition_wanted = false;
  bool seen_ignition_switch = false;
  uint16_t sent_width_us = 0;
  uint32_t sent_at_ms = 0;
};

enum class ScreenIgnition : uint8_t { None, On, Off };

constexpr uint32_t kScreenHoldLimitMs = 800;

constexpr bool screen_hold_active(bool asked, uint32_t age_ms) {
  return asked && age_ms < kScreenHoldLimitMs;
}

struct Input {
  uint32_t now_ms = 0;
  bool enabled = false;
  bool alive = false;
  bool ignition_switch = false;
  ScreenIgnition screen_ignition = ScreenIgnition::None;
  bool starter_button = false;
  KnobSignal knob = KnobSignal::None;
  uint16_t knob_width_us = 0;
  bool edge_ignition = false;
  bool edge_cranking = false;
  PendingOwner pending = PendingOwner::None;
  bool knob_unconfirmed = false;
};

struct Decision {
  Kind kind = Kind::None;
  uint16_t width_us = 0;
};

constexpr KnobSignal classify_knob(bool signal_seen, uint16_t width_us, uint32_t signal_age_ms,
                                   const Settings& settings) {
  if (!signal_seen || signal_age_ms > settings.knob_timeout_ms) return KnobSignal::None;
  if (width_us < settings.knob_valid_min_us || width_us > settings.knob_valid_max_us) {
    return KnobSignal::None;
  }
  return width_us < settings.knob_idle_below_us ? KnobSignal::Idle : KnobSignal::Open;
}

Decision step(State& state, const Settings& settings, const Input& input);

const char* knob_text(KnobSignal knob);
const char* told_text(Told told);

}
