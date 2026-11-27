#pragma once

#include <stdint.h>

namespace supply_voltage {

constexpr uint32_t kDividerRatio = 5;
constexpr uint32_t kPinCeilingMv = 3000;
constexpr uint32_t kPinLimitMv = 3300;
constexpr uint32_t kHighestRailMv = kDividerRatio * kPinCeilingMv;
constexpr uint32_t kChargingBatteryMv = 14800;

enum class State : uint8_t { Off, Ok, Over };

struct Reading {
  State state = State::Off;
  uint16_t millivolts = 0;
};

constexpr Reading kRailOff{State::Off, 0};
constexpr Reading kRailOver{State::Over, 0};

constexpr Reading interpret(bool enabled, uint32_t pin_millivolts) {
  if (!enabled) return kRailOff;
  if (pin_millivolts >= kPinCeilingMv) return kRailOver;
  return Reading{State::Ok, static_cast<uint16_t>(pin_millivolts * kDividerRatio)};
}

const char* state_text(State state);

}

namespace wind_speed {

constexpr uint16_t kCupSensorTenthMmPerPulse = 875;
constexpr uint16_t kHighestCmPerS = 65535;
constexpr uint64_t kTenthMmPerSToCmPerS = 100;
constexpr uint64_t kMsPerSecond = 1000;

enum class State : uint8_t { Off, Ok };

struct Reading {
  State state = State::Off;
  uint16_t cm_per_s = 0;
};

constexpr Reading kWindOff{State::Off, 0};
constexpr Reading kWindStill{State::Ok, 0};

constexpr Reading interpret(bool enabled, uint32_t pulses, uint32_t elapsed_ms,
                            uint16_t tenth_mm_per_pulse) {
  if (!enabled) return kWindOff;
  if (elapsed_ms == 0) return kWindStill;
  const uint64_t tenth_mm = static_cast<uint64_t>(pulses) * tenth_mm_per_pulse;
  const uint64_t cm_per_s = tenth_mm * kMsPerSecond / elapsed_ms / kTenthMmPerSToCmPerS;
  if (cm_per_s > kHighestCmPerS) return Reading{State::Ok, kHighestCmPerS};
  return Reading{State::Ok, static_cast<uint16_t>(cm_per_s)};
}

const char* state_text(State state);

}

namespace fuel_scale {

constexpr uint32_t kRawMask = 0x00FFFFFFu;
constexpr uint32_t kRawSignBit = 0x00800000u;
constexpr int32_t kRawSpan = 0x01000000;
constexpr uint32_t kRawRailedHigh = 0x007FFFFFu;
constexpr uint32_t kRawRailedLow = 0x00800000u;
constexpr uint16_t kHighestGrams = 65535;
constexpr uint32_t kSilentAfterMs = 1000;
constexpr int64_t kGramsPerKilogram = 1000;
constexpr uint8_t kNoPercent = 255;
constexpr uint8_t kFullPercent = 100;

enum class State : uint8_t { Off, Silent, Ok, Uncalibrated };

struct Calibration {
  int32_t empty_count = 0;
  int32_t counts_per_kilogram = 0;
};

struct Sample {
  bool taken = false;
  uint32_t raw = 0;
  uint32_t taken_ms = 0;
};

struct Reading {
  State state = State::Off;
  uint16_t grams = 0;
};

constexpr Reading kScaleOff{State::Off, 0};
constexpr Reading kScaleSilent{State::Silent, 0};
constexpr Reading kScaleUncalibrated{State::Uncalibrated, 0};

constexpr int32_t signed_count(uint32_t raw) {
  const uint32_t kept = raw & kRawMask;
  if ((kept & kRawSignBit) != 0) return static_cast<int32_t>(kept) - kRawSpan;
  return static_cast<int32_t>(kept);
}

constexpr bool railed(uint32_t raw) {
  const uint32_t kept = raw & kRawMask;
  return kept == kRawRailedHigh || kept == kRawRailedLow;
}

constexpr uint16_t grams_on_scale(int32_t count, const Calibration& calibration) {
  if (calibration.counts_per_kilogram == 0) return 0;
  const int64_t above_empty = static_cast<int64_t>(count) - calibration.empty_count;
  const int64_t grams = above_empty * kGramsPerKilogram / calibration.counts_per_kilogram;
  if (grams <= 0) return 0;
  if (grams > kHighestGrams) return kHighestGrams;
  return static_cast<uint16_t>(grams);
}

constexpr int32_t counts_per_kilogram(int32_t empty_count, int32_t loaded_count,
                                      uint32_t loaded_grams) {
  if (loaded_grams == 0) return 0;
  const int64_t above_empty = static_cast<int64_t>(loaded_count) - empty_count;
  return static_cast<int32_t>(above_empty * kGramsPerKilogram / loaded_grams);
}

constexpr Reading interpret(bool enabled, const Sample& sample, uint32_t now_ms,
                            const Calibration& calibration) {
  if (!enabled) return kScaleOff;
  if (!sample.taken || (now_ms - sample.taken_ms) > kSilentAfterMs) return kScaleSilent;
  if (railed(sample.raw)) return kScaleSilent;
  if (calibration.counts_per_kilogram == 0) return kScaleUncalibrated;
  return Reading{State::Ok, grams_on_scale(signed_count(sample.raw), calibration)};
}

constexpr uint8_t percent_of_full(uint16_t grams, uint16_t full_grams) {
  if (full_grams == 0) return kNoPercent;
  if (grams >= full_grams) return kFullPercent;
  return static_cast<uint8_t>(static_cast<uint32_t>(grams) * kFullPercent / full_grams);
}

const char* state_text(State state);

}

namespace fuel_flow {

constexpr uint16_t kHighestMlPerMin = 65535;
constexpr uint16_t kHighestUsedMl = 65535;
constexpr uint32_t kHighestPulsesPerLitre = 10000000;
constexpr uint64_t kMlPerLitre = 1000;
constexpr uint64_t kMsPerMinute = 60000;

enum class State : uint8_t { Off, Ok, Uncalibrated };

struct Reading {
  State state = State::Off;
  uint16_t ml_per_min = 0;
  uint16_t used_ml = 0;
};

constexpr Reading kFlowOff{State::Off, 0, 0};
constexpr Reading kFlowUncalibrated{State::Uncalibrated, 0, 0};

constexpr uint16_t ml_per_minute(uint32_t pulses, uint32_t elapsed_ms, uint32_t pulses_per_litre) {
  if (pulses_per_litre == 0 || elapsed_ms == 0) return 0;
  const uint64_t litres_times_ms = static_cast<uint64_t>(pulses) * kMlPerLitre * kMsPerMinute;
  const uint64_t ml_per_min = litres_times_ms / elapsed_ms / pulses_per_litre;
  if (ml_per_min > kHighestMlPerMin) return kHighestMlPerMin;
  return static_cast<uint16_t>(ml_per_min);
}

constexpr uint16_t millilitres_used(uint32_t total_pulses, uint32_t pulses_per_litre) {
  if (pulses_per_litre == 0) return 0;
  const uint64_t used_ml = static_cast<uint64_t>(total_pulses) * kMlPerLitre / pulses_per_litre;
  if (used_ml > kHighestUsedMl) return kHighestUsedMl;
  return static_cast<uint16_t>(used_ml);
}

constexpr uint32_t pulses_per_litre_from(uint32_t pulses, uint32_t measured_ml) {
  if (measured_ml == 0) return 0;
  const uint64_t per_litre = static_cast<uint64_t>(pulses) * kMlPerLitre / measured_ml;
  if (per_litre > kHighestPulsesPerLitre) return 0;
  return static_cast<uint32_t>(per_litre);
}

constexpr Reading interpret(bool enabled, uint32_t window_pulses, uint32_t elapsed_ms,
                            uint32_t total_pulses, uint32_t pulses_per_litre) {
  if (!enabled) return kFlowOff;
  if (pulses_per_litre == 0) return kFlowUncalibrated;
  return Reading{State::Ok, ml_per_minute(window_pulses, elapsed_ms, pulses_per_litre),
                 millilitres_used(total_pulses, pulses_per_litre)};
}

constexpr State state_of(uint8_t byte) {
  if (byte == static_cast<uint8_t>(State::Ok)) return State::Ok;
  if (byte == static_cast<uint8_t>(State::Uncalibrated)) return State::Uncalibrated;
  return State::Off;
}

const char* state_text(State state);

}

namespace sensor_states {

constexpr uint8_t kTwoBits = 0x03u;
constexpr uint8_t kCdiShift = 0;
constexpr uint8_t kServoShift = 2;
constexpr uint8_t kWindShift = 4;
constexpr uint8_t kFuelShift = 6;

constexpr uint8_t pack(supply_voltage::State cdi, supply_voltage::State servo,
                       wind_speed::State wind, fuel_scale::State fuel) {
  return static_cast<uint8_t>((static_cast<uint8_t>(cdi) << kCdiShift) |
                              (static_cast<uint8_t>(servo) << kServoShift) |
                              (static_cast<uint8_t>(wind) << kWindShift) |
                              (static_cast<uint8_t>(fuel) << kFuelShift));
}

constexpr supply_voltage::State supply_of(uint8_t two_bits) {
  if (two_bits == static_cast<uint8_t>(supply_voltage::State::Ok)) return supply_voltage::State::Ok;
  if (two_bits == static_cast<uint8_t>(supply_voltage::State::Over)) {
    return supply_voltage::State::Over;
  }
  return supply_voltage::State::Off;
}

constexpr supply_voltage::State cdi_of(uint8_t packed) {
  return supply_of(static_cast<uint8_t>((packed >> kCdiShift) & kTwoBits));
}

constexpr supply_voltage::State servo_of(uint8_t packed) {
  return supply_of(static_cast<uint8_t>((packed >> kServoShift) & kTwoBits));
}

constexpr wind_speed::State wind_of(uint8_t packed) {
  const uint8_t two_bits = static_cast<uint8_t>((packed >> kWindShift) & kTwoBits);
  if (two_bits == static_cast<uint8_t>(wind_speed::State::Ok)) return wind_speed::State::Ok;
  return wind_speed::State::Off;
}

constexpr fuel_scale::State fuel_of(uint8_t packed) {
  return static_cast<fuel_scale::State>((packed >> kFuelShift) & kTwoBits);
}

}
