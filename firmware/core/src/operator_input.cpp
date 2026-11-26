#include "operator_input.h"

#include <stddef.h>
#include <utility>

namespace operator_input {

namespace {

uint16_t width_distance(uint16_t first, uint16_t second) {
  return first > second ? first - second : second - first;
}

}

namespace knob_voltage_laws {

constexpr bool broken_wire_is_no_signal(const KnobVoltage& voltage, const Settings& settings) {
  for (uint32_t millivolts = voltage.fault_from_mv; millivolts <= kKnobHighestReadingMv;
       ++millivolts) {
    const KnobReading reading = knob_reading(static_cast<uint16_t>(millivolts), voltage);
    if (reading.present) return false;
    if (classify_knob(reading.present, reading.width_us, 0, settings) != KnobSignal::None) {
      return false;
    }
  }
  return true;
}

constexpr bool low_reading_is_idle(const KnobVoltage& voltage, const Settings& settings) {
  for (uint32_t millivolts = 0; millivolts < voltage.idle_below_mv; ++millivolts) {
    const KnobReading reading = knob_reading(static_cast<uint16_t>(millivolts), voltage);
    if (!reading.present || reading.width_us != kKnobIdleWidthUs) return false;
    if (classify_knob(reading.present, reading.width_us, 0, settings) != KnobSignal::Idle) {
      return false;
    }
  }
  return true;
}

constexpr bool width_stays_in_servo_range(const KnobVoltage& voltage, const Settings& settings) {
  for (uint32_t millivolts = 0; millivolts <= kKnobHighestReadingMv; ++millivolts) {
    const KnobReading reading = knob_reading(static_cast<uint16_t>(millivolts), voltage);
    if (!reading.present) continue;
    if (reading.width_us < kKnobIdleWidthUs || reading.width_us > kKnobFullWidthUs) return false;
    if (classify_knob(reading.present, reading.width_us, 0, settings) == KnobSignal::None) {
      return false;
    }
  }
  return true;
}

constexpr bool more_voltage_never_less_throttle(const KnobVoltage& voltage) {
  constexpr uint16_t kLargestStepUs = 2;
  for (uint32_t millivolts = 1; millivolts <= kKnobHighestReadingMv; ++millivolts) {
    const KnobReading lower = knob_reading(static_cast<uint16_t>(millivolts - 1), voltage);
    const KnobReading higher = knob_reading(static_cast<uint16_t>(millivolts), voltage);
    if (!lower.present || !higher.present) continue;
    if (higher.width_us < lower.width_us) return false;
    if (higher.width_us - lower.width_us > kLargestStepUs) return false;
  }
  return true;
}

constexpr bool full_level_gives_full_width(const KnobVoltage& voltage) {
  if (voltage.full_at_mv >= voltage.fault_from_mv) return false;
  if (knob_reading(voltage.idle_below_mv, voltage).width_us != kKnobIdleWidthUs) return false;
  for (uint32_t millivolts = voltage.full_at_mv; millivolts < voltage.fault_from_mv; ++millivolts) {
    const KnobReading reading = knob_reading(static_cast<uint16_t>(millivolts), voltage);
    if (!reading.present || reading.width_us != kKnobFullWidthUs) return false;
  }
  return true;
}

constexpr KnobVoltage voltage_at(size_t level) {
  KnobVoltage voltage;
  voltage.full_at_mv = kKnobFullLevelsMv[level];
  return voltage;
}

constexpr Settings settings_with_idle_below(uint16_t idle_below_us) {
  Settings settings;
  settings.knob_idle_below_us = idle_below_us;
  return settings;
}

constexpr bool at_every_idle_setting(bool (*law)(const KnobVoltage&, const Settings&),
                                     const KnobVoltage& voltage) {
  return law(voltage, Settings{}) &&
         law(voltage, settings_with_idle_below(kKnobIdleBelowLowestUs)) &&
         law(voltage, settings_with_idle_below(kKnobIdleBelowHighestUs));
}

template <size_t Level>
constexpr bool kBrokenWireIsNoSignal =
    at_every_idle_setting(broken_wire_is_no_signal, voltage_at(Level));
template <size_t Level>
constexpr bool kLowReadingIsIdle = at_every_idle_setting(low_reading_is_idle, voltage_at(Level));
template <size_t Level>
constexpr bool kWidthStaysInServoRange =
    at_every_idle_setting(width_stays_in_servo_range, voltage_at(Level));
template <size_t Level>
constexpr bool kMoreVoltageNeverLessThrottle = more_voltage_never_less_throttle(voltage_at(Level));
template <size_t Level>
constexpr bool kFullLevelGivesFullWidth = full_level_gives_full_width(voltage_at(Level));

template <size_t... Level>
constexpr bool broken_wire_is_no_signal_at(std::index_sequence<Level...>) {
  return (kBrokenWireIsNoSignal<Level> && ...);
}
template <size_t... Level>
constexpr bool low_reading_is_idle_at(std::index_sequence<Level...>) {
  return (kLowReadingIsIdle<Level> && ...);
}
template <size_t... Level>
constexpr bool width_stays_in_servo_range_at(std::index_sequence<Level...>) {
  return (kWidthStaysInServoRange<Level> && ...);
}
template <size_t... Level>
constexpr bool more_voltage_never_less_throttle_at(std::index_sequence<Level...>) {
  return (kMoreVoltageNeverLessThrottle<Level> && ...);
}
template <size_t... Level>
constexpr bool full_level_gives_full_width_at(std::index_sequence<Level...>) {
  return (kFullLevelGivesFullWidth<Level> && ...);
}

constexpr size_t kLevelCount = sizeof(kKnobFullLevelsMv) / sizeof(kKnobFullLevelsMv[0]);
using EveryLevel = std::make_index_sequence<kLevelCount>;

static_assert(knob_full_level_allowed(KnobVoltage{}.full_at_mv),
              "the shipped full level is one of the checked levels");
static_assert(broken_wire_is_no_signal_at(EveryLevel{}), "law V1 BrokenWireIsNoSignal");
static_assert(low_reading_is_idle_at(EveryLevel{}), "law V2 LowReadingIsIdle");
static_assert(width_stays_in_servo_range_at(EveryLevel{}), "law V3 WidthStaysInServoRange");
static_assert(more_voltage_never_less_throttle_at(EveryLevel{}),
              "law V4 MoreVoltageNeverLessThrottle");
static_assert(full_level_gives_full_width_at(EveryLevel{}), "law V5 FullLevelGivesFullWidth");

}

namespace screen_hold_laws {

constexpr uint32_t kLongestAgeMs = UINT32_MAX;

static_assert(screen_hold_active(true, 0), "law H1 FreshHoldCranks");
static_assert(screen_hold_active(true, kScreenHoldLimitMs - 1), "law H1 FreshHoldCranks");
static_assert(!screen_hold_active(true, kScreenHoldLimitMs), "law H2 UnrefreshedHoldLetsGo");
static_assert(!screen_hold_active(true, kLongestAgeMs), "law H2 UnrefreshedHoldLetsGo");
static_assert(!screen_hold_active(false, 0), "law H3 NoHoldWithoutAsking");
static_assert(kScreenHoldLimitMs <= 1000, "law H2 UnrefreshedHoldLetsGo");

}

Decision step(State& state, const Settings& settings, const Input& input) {
  const bool can = input.enabled && input.alive;
  const bool press_starter = input.enabled && input.starter_button && !state.seen_starter_button;

  const bool rocker_moved = input.ignition_switch != state.seen_ignition_switch;
  const bool off_asked = input.screen_ignition == ScreenIgnition::Off ||
                         (rocker_moved && !input.ignition_switch);
  const bool on_asked = (input.screen_ignition == ScreenIgnition::On && input.alive) ||
                        (rocker_moved && input.ignition_switch);
  const bool wanted1 =
      (!input.enabled || off_asked) ? false : (on_asked ? true : state.ignition_wanted);

  const bool armed1 = (!input.enabled || !input.alive || input.knob == KnobSignal::None ||
                       !wanted1)
                          ? false
                          : (input.knob == KnobSignal::Idle ? true : state.armed);
  const Told told1 = (!can || input.knob_unconfirmed) ? Told::Unknown : state.told;

  const bool free_to_send =
      input.pending == PendingOwner::None || input.pending == PendingOwner::Knob;
  const bool want_open = input.knob == KnobSignal::Open && armed1;
  const bool spaced = (input.now_ms - state.sent_at_ms) >= settings.resend_every_ms;
  const bool moved =
      width_distance(input.knob_width_us, state.sent_width_us) >= settings.resend_step_us;
  const bool open_due = want_open && input.pending == PendingOwner::None && spaced &&
                        (told1 != Told::Open || moved);
  const bool idle_due = !want_open && free_to_send && told1 != Told::Idle;
  const Kind knob_kind =
      !can ? Kind::None
           : (open_due ? Kind::ThrottleOpen : (idle_due ? Kind::ThrottleIdle : Kind::None));
  const bool stop_due =
      can && !wanted1 && input.edge_ignition && input.pending != PendingOwner::SwitchStop;
  const bool on_due = can && wanted1 && !input.edge_ignition && free_to_send;
  const bool start_due = can && press_starter && wanted1;
  const bool release_due = can && !input.starter_button && input.edge_cranking && free_to_send;
  const Kind kind =
      stop_due ? Kind::Stop
               : (on_due ? Kind::IgnitionOn
                         : (start_due ? Kind::Start
                                      : (release_due ? Kind::StartRelease : knob_kind)));

  state.seen_starter_button = input.enabled ? input.starter_button : true;
  state.armed = armed1;
  state.ignition_wanted = wanted1;
  state.seen_ignition_switch = input.enabled ? input.ignition_switch : false;
  const bool replaced_knob_command =
      (kind == Kind::Start || kind == Kind::StartRelease || kind == Kind::IgnitionOn) &&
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
