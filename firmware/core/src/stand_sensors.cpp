#include "stand_sensors.h"

namespace supply_voltage {

namespace laws {

constexpr uint32_t kHighestAdcReadingMv = 4095;
constexpr uint32_t kTwelveVoltsAtThePinMv = 2400;
constexpr uint32_t kFiveVoltsAtThePinMv = 1000;

constexpr bool same(const Reading& reading, State state, uint16_t millivolts) {
  return reading.state == state && reading.millivolts == millivolts;
}

constexpr bool switched_off_is_not_a_reading() {
  for (uint32_t pin_mv = 0; pin_mv <= kHighestAdcReadingMv; ++pin_mv) {
    if (!same(interpret(false, pin_mv), State::Off, 0)) return false;
  }
  return true;
}

constexpr bool rail_is_five_times_the_pin() {
  for (uint32_t pin_mv = 0; pin_mv < kPinCeilingMv; ++pin_mv) {
    if (!same(interpret(true, pin_mv), State::Ok, static_cast<uint16_t>(pin_mv * 5))) return false;
  }
  return true;
}

constexpr bool top_of_range_is_not_a_reading() {
  for (uint32_t pin_mv = kPinCeilingMv; pin_mv <= kHighestAdcReadingMv; ++pin_mv) {
    if (!same(interpret(true, pin_mv), State::Over, 0)) return false;
  }
  return true;
}

static_assert(switched_off_is_not_a_reading(), "law U1 SwitchedOffRailIsNotAReading");
static_assert(rail_is_five_times_the_pin(), "law U2 RailIsFiveTimesThePin");
static_assert(same(interpret(true, kTwelveVoltsAtThePinMv), State::Ok, 12000),
              "law U2 RailIsFiveTimesThePin");
static_assert(same(interpret(true, kFiveVoltsAtThePinMv), State::Ok, 5000),
              "law U2 RailIsFiveTimesThePin");
static_assert(top_of_range_is_not_a_reading(), "law U3 TopOfRangeIsNotAReading");
static_assert(same(interpret(true, 0), State::Ok, 0), "law U4 DeadRailReadsZero");
static_assert(kHighestRailMv >= kChargingBatteryMv, "law U5 ChargingBatteryFits");
static_assert(kHighestRailMv <= kPinLimitMv * kDividerRatio, "law U5 ChargingBatteryFits");

}

const char* state_text(State state) {
  switch (state) {
    case State::Off: return "off";
    case State::Ok: return "ok";
    case State::Over: return "over";
  }
  return "?";
}

}

namespace wind_speed {

namespace laws {

constexpr uint32_t kOneSecondMs = 1000;
constexpr uint32_t kMostPulsesTried = 5000;
constexpr uint16_t kLargestSetting = 65535;
constexpr uint32_t kMostPulsesCounted = 0xFFFFFFFFu;

constexpr bool same(const Reading& reading, State state, uint16_t cm_per_s) {
  return reading.state == state && reading.cm_per_s == cm_per_s;
}

constexpr bool more_pulses_never_slower(uint16_t tenth_mm_per_pulse) {
  for (uint32_t pulses = 1; pulses <= kMostPulsesTried; ++pulses) {
    const Reading fewer = interpret(true, pulses - 1, kOneSecondMs, tenth_mm_per_pulse);
    const Reading more = interpret(true, pulses, kOneSecondMs, tenth_mm_per_pulse);
    if (more.cm_per_s < fewer.cm_per_s) return false;
  }
  return true;
}

static_assert(same(interpret(false, 20, kOneSecondMs, kCupSensorTenthMmPerPulse), State::Off, 0),
              "law W1 SwitchedOffWindIsNotAReading");
static_assert(same(interpret(true, 0, kOneSecondMs, kCupSensorTenthMmPerPulse), State::Ok, 0),
              "law W2 StillAirIsZero");
static_assert(same(interpret(true, 0, kOneSecondMs, kLargestSetting), State::Ok, 0),
              "law W2 StillAirIsZero");
static_assert(same(interpret(true, 20, kOneSecondMs, kCupSensorTenthMmPerPulse), State::Ok, 175),
              "law W3 TwentyPulsesASecondIsTheCupSensorsSpeed");
static_assert(same(interpret(true, 40, 2 * kOneSecondMs, kCupSensorTenthMmPerPulse), State::Ok, 175),
              "law W3 TwentyPulsesASecondIsTheCupSensorsSpeed");
static_assert(more_pulses_never_slower(kCupSensorTenthMmPerPulse), "law W4 MorePulsesNeverSlower");
static_assert(more_pulses_never_slower(kLargestSetting), "law W4 MorePulsesNeverSlower");
static_assert(same(interpret(true, kMostPulsesCounted, 1, kLargestSetting), State::Ok,
                   kHighestCmPerS),
              "law W5 SpeedNeverWraps");
static_assert(same(interpret(true, 7500, kOneSecondMs, kCupSensorTenthMmPerPulse), State::Ok,
                   kHighestCmPerS),
              "law W5 SpeedNeverWraps");
static_assert(same(interpret(true, 20, 0, kCupSensorTenthMmPerPulse), State::Ok, 0),
              "law W6 NoTimeNoSpeed");

}

const char* state_text(State state) {
  switch (state) {
    case State::Off: return "off";
    case State::Ok: return "ok";
  }
  return "?";
}

}

namespace fuel_scale {

namespace laws {

constexpr int32_t kEmptyCount = 84000;
constexpr int32_t kCountsPerKilogram = 430000;
constexpr Calibration kCalibrated{kEmptyCount, kCountsPerKilogram};
constexpr Calibration kWiredBackwards{-kEmptyCount, -kCountsPerKilogram};
constexpr Calibration kNotCalibrated{kEmptyCount, 0};
constexpr int32_t kHighestCount = 8388607;
constexpr int32_t kLowestCount = -8388608;
constexpr uint32_t kNowMs = 50000;

constexpr bool same(const Reading& reading, State state, uint16_t grams) {
  return reading.state == state && reading.grams == grams;
}

constexpr Sample fresh(int32_t count) {
  return Sample{true, static_cast<uint32_t>(count) & kRawMask, kNowMs};
}

constexpr bool percent_stays_within_the_tank(uint16_t full_grams) {
  for (uint32_t grams = 0; grams <= kHighestGrams; grams += 5) {
    if (percent_of_full(static_cast<uint16_t>(grams), full_grams) > kFullPercent) return false;
  }
  return true;
}

constexpr bool mass_never_wraps(const Calibration& calibration) {
  constexpr int32_t kCountStep = 4099;
  uint16_t lighter = 0;
  for (int64_t count = calibration.empty_count; count <= kHighestCount; count += kCountStep) {
    const uint16_t heavier = grams_on_scale(static_cast<int32_t>(count), calibration);
    if (heavier < lighter) return false;
    lighter = heavier;
  }
  return true;
}

static_assert(signed_count(0x000000u) == 0, "law F1 SignBitMeansBelowZero");
static_assert(signed_count(0x7FFFFFu) == kHighestCount, "law F1 SignBitMeansBelowZero");
static_assert(signed_count(0x800000u) == kLowestCount, "law F1 SignBitMeansBelowZero");
static_assert(signed_count(0xFFFFFFu) == -1, "law F1 SignBitMeansBelowZero");
static_assert(signed_count(0xFFFFFFFFu) == -1, "law F1 SignBitMeansBelowZero");

static_assert(grams_on_scale(kEmptyCount, kCalibrated) == 0, "law F2 EmptyTankReadsZero");
static_assert(grams_on_scale(-kEmptyCount, kWiredBackwards) == 0, "law F2 EmptyTankReadsZero");

static_assert(grams_on_scale(kEmptyCount + kCountsPerKilogram, kCalibrated) == 1000,
              "law F3 KnownWeightReadsItself");
static_assert(grams_on_scale(kEmptyCount + kCountsPerKilogram / 2, kCalibrated) == 500,
              "law F3 KnownWeightReadsItself");
static_assert(grams_on_scale(kEmptyCount + 3 * kCountsPerKilogram, kCalibrated) == 3000,
              "law F3 KnownWeightReadsItself");
static_assert(grams_on_scale(-kEmptyCount - kCountsPerKilogram, kWiredBackwards) == 1000,
              "law F3 KnownWeightReadsItself");

static_assert(grams_on_scale(kEmptyCount - 1, kCalibrated) == 0, "law F4 LighterThanEmptyIsZero");
static_assert(grams_on_scale(kLowestCount, kCalibrated) == 0, "law F4 LighterThanEmptyIsZero");
static_assert(grams_on_scale(kHighestCount, kWiredBackwards) == 0,
              "law F4 LighterThanEmptyIsZero");

static_assert(mass_never_wraps(kCalibrated), "law F5 MassNeverWraps");
static_assert(mass_never_wraps(Calibration{0, 100}), "law F5 MassNeverWraps");
static_assert(grams_on_scale(kHighestCount, Calibration{kLowestCount, 1}) == kHighestGrams,
              "law F5 MassNeverWraps");

static_assert(same(interpret(false, fresh(kEmptyCount + kCountsPerKilogram), kNowMs, kCalibrated),
                   State::Off, 0),
              "law F6 SwitchedOffScaleIsNotAReading");

static_assert(same(interpret(true, Sample{}, kNowMs, kCalibrated), State::Silent, 0),
              "law F7 SilentChipIsNotAWeight");
static_assert(same(interpret(true, fresh(kEmptyCount + kCountsPerKilogram),
                             kNowMs + kSilentAfterMs + 1, kCalibrated),
                   State::Silent, 0),
              "law F7 SilentChipIsNotAWeight");
static_assert(same(interpret(true, fresh(kEmptyCount + kCountsPerKilogram), kNowMs + kSilentAfterMs,
                             kCalibrated),
                   State::Ok, 1000),
              "law F7 SilentChipIsNotAWeight");
static_assert(same(interpret(true, fresh(kHighestCount), kNowMs, kCalibrated), State::Silent, 0),
              "law F7 SilentChipIsNotAWeight");
static_assert(same(interpret(true, fresh(kLowestCount), kNowMs, kCalibrated), State::Silent, 0),
              "law F7 SilentChipIsNotAWeight");

static_assert(same(interpret(true, fresh(kEmptyCount + kCountsPerKilogram), kNowMs, kNotCalibrated),
                   State::Uncalibrated, 0),
              "law F8 NoCalibrationNoWeight");
static_assert(grams_on_scale(kEmptyCount + kCountsPerKilogram, kNotCalibrated) == 0,
              "law F8 NoCalibrationNoWeight");

static_assert(counts_per_kilogram(kEmptyCount, kEmptyCount + kCountsPerKilogram, 1000) ==
                  kCountsPerKilogram,
              "law F9 KnownWeightSetsTheScale");
static_assert(counts_per_kilogram(kEmptyCount, kEmptyCount + kCountsPerKilogram / 2, 500) ==
                  kCountsPerKilogram,
              "law F9 KnownWeightSetsTheScale");
static_assert(counts_per_kilogram(-kEmptyCount, -kEmptyCount - kCountsPerKilogram, 1000) ==
                  -kCountsPerKilogram,
              "law F9 KnownWeightSetsTheScale");
static_assert(counts_per_kilogram(kEmptyCount, kEmptyCount + kCountsPerKilogram, 0) == 0,
              "law F9 KnownWeightSetsTheScale");

static_assert(percent_of_full(1500, 0) == kNoPercent, "law F10 PercentStaysWithinTheTank");
static_assert(percent_of_full(0, 3000) == 0, "law F10 PercentStaysWithinTheTank");
static_assert(percent_of_full(1500, 3000) == 50, "law F10 PercentStaysWithinTheTank");
static_assert(percent_of_full(3000, 3000) == 100, "law F10 PercentStaysWithinTheTank");
static_assert(percent_of_full(65535, 3000) == 100, "law F10 PercentStaysWithinTheTank");
static_assert(percent_stays_within_the_tank(3000), "law F10 PercentStaysWithinTheTank");
static_assert(percent_stays_within_the_tank(1), "law F10 PercentStaysWithinTheTank");
static_assert(percent_stays_within_the_tank(65535), "law F10 PercentStaysWithinTheTank");

}

const char* state_text(State state) {
  switch (state) {
    case State::Off: return "off";
    case State::Silent: return "silent";
    case State::Ok: return "ok";
    case State::Uncalibrated: return "uncalibrated";
  }
  return "?";
}

}

namespace fuel_flow {

namespace laws {

constexpr uint32_t kRoundSensor = 1000;
constexpr uint32_t kSmallHallSensor = 5880;
constexpr uint32_t kFiveSecondsMs = 5000;
constexpr uint32_t kOneMinuteMs = 60000;
constexpr uint32_t kMostPulsesTried = 7000;
constexpr uint32_t kMostPulsesCounted = 0xFFFFFFFFu;

constexpr bool same(const Reading& reading, State state, uint16_t ml_per_min, uint16_t used_ml) {
  return reading.state == state && reading.ml_per_min == ml_per_min && reading.used_ml == used_ml;
}

constexpr bool more_pulses_never_less_flow(uint32_t pulses_per_litre) {
  for (uint32_t pulses = 1; pulses <= kMostPulsesTried; ++pulses) {
    if (ml_per_minute(pulses, kFiveSecondsMs, pulses_per_litre) <
        ml_per_minute(pulses - 1, kFiveSecondsMs, pulses_per_litre)) {
      return false;
    }
  }
  return true;
}

constexpr bool used_fuel_never_goes_down(uint32_t pulses_per_litre) {
  constexpr uint32_t kPulseStep = 997;
  uint16_t before = 0;
  for (uint64_t pulses = 0; pulses <= 200000000u; pulses += kPulseStep * 1000) {
    const uint16_t now = millilitres_used(static_cast<uint32_t>(pulses), pulses_per_litre);
    if (now < before) return false;
    before = now;
  }
  return true;
}

static_assert(same(interpret(false, 50, kFiveSecondsMs, 500, kRoundSensor), State::Off, 0, 0),
              "law Q1 SwitchedOffFlowIsNotAReading");
static_assert(same(interpret(true, 0, kFiveSecondsMs, 0, kRoundSensor), State::Ok, 0, 0),
              "law Q2 NoPulsesIsNoFlow");
static_assert(same(interpret(true, 0, kFiveSecondsMs, 0, kSmallHallSensor), State::Ok, 0, 0),
              "law Q2 NoPulsesIsNoFlow");
static_assert(ml_per_minute(50, kOneMinuteMs, kRoundSensor) == 50,
              "law Q3 KnownSensorReadsItsFlow");
static_assert(ml_per_minute(5, kFiveSecondsMs, kRoundSensor) == 60,
              "law Q3 KnownSensorReadsItsFlow");
static_assert(ml_per_minute(98, 1000, kSmallHallSensor) == 1000,
              "law Q3 KnownSensorReadsItsFlow");
static_assert(same(interpret(true, 5, kFiveSecondsMs, 500, kRoundSensor), State::Ok, 60, 500),
              "law Q3 KnownSensorReadsItsFlow");
static_assert(more_pulses_never_less_flow(kRoundSensor), "law Q4 MorePulsesNeverLessFlow");
static_assert(more_pulses_never_less_flow(kSmallHallSensor), "law Q4 MorePulsesNeverLessFlow");
static_assert(ml_per_minute(kMostPulsesCounted, 1, 1) == kHighestMlPerMin,
              "law Q5 FlowNeverWraps");
static_assert(ml_per_minute(6000, kFiveSecondsMs, kRoundSensor) == kHighestMlPerMin,
              "law Q5 FlowNeverWraps");
static_assert(same(interpret(true, 50, kFiveSecondsMs, 500, 0), State::Uncalibrated, 0, 0),
              "law Q6 NoFactorNoFlow");
static_assert(ml_per_minute(50, kFiveSecondsMs, 0) == 0, "law Q6 NoFactorNoFlow");
static_assert(millilitres_used(500, 0) == 0, "law Q6 NoFactorNoFlow");
static_assert(ml_per_minute(50, 0, kRoundSensor) == 0, "law Q7 NoTimeNoFlow");
static_assert(millilitres_used(1000, kRoundSensor) == 1000, "law Q8 UsedFuelCountsEveryPulse");
static_assert(millilitres_used(5880, kSmallHallSensor) == 1000,
              "law Q8 UsedFuelCountsEveryPulse");
static_assert(millilitres_used(2940, kSmallHallSensor) == 500, "law Q8 UsedFuelCountsEveryPulse");
static_assert(millilitres_used(0, kSmallHallSensor) == 0, "law Q8 UsedFuelCountsEveryPulse");
static_assert(used_fuel_never_goes_down(kRoundSensor), "law Q8 UsedFuelCountsEveryPulse");
static_assert(used_fuel_never_goes_down(kSmallHallSensor), "law Q8 UsedFuelCountsEveryPulse");
static_assert(millilitres_used(kMostPulsesCounted, 1) == kHighestUsedMl,
              "law Q8 UsedFuelCountsEveryPulse");
static_assert(pulses_per_litre_from(1176, 200) == kSmallHallSensor,
              "law Q9 MeasuredVolumeSetsTheFactor");
static_assert(millilitres_used(1176, pulses_per_litre_from(1176, 200)) == 200,
              "law Q9 MeasuredVolumeSetsTheFactor");
static_assert(pulses_per_litre_from(0, 200) == 0, "law Q9 MeasuredVolumeSetsTheFactor");
static_assert(pulses_per_litre_from(1176, 0) == 0, "law Q9 MeasuredVolumeSetsTheFactor");
static_assert(pulses_per_litre_from(kMostPulsesCounted, 1) == 0,
              "law Q9 MeasuredVolumeSetsTheFactor");
static_assert(state_of(static_cast<uint8_t>(State::Off)) == State::Off &&
                  state_of(static_cast<uint8_t>(State::Ok)) == State::Ok &&
                  state_of(static_cast<uint8_t>(State::Uncalibrated)) == State::Uncalibrated,
              "law Q10 FlowStateSurvivesTheFrame");
static_assert(state_of(3) == State::Off && state_of(255) == State::Off,
              "law Q10 FlowStateSurvivesTheFrame");

}

const char* state_text(State state) {
  switch (state) {
    case State::Off: return "off";
    case State::Ok: return "ok";
    case State::Uncalibrated: return "uncalibrated";
  }
  return "?";
}

}

namespace sensor_states {

namespace laws {

constexpr supply_voltage::State kSupplyStates[] = {
    supply_voltage::State::Off, supply_voltage::State::Ok, supply_voltage::State::Over};
constexpr wind_speed::State kWindStates[] = {wind_speed::State::Off, wind_speed::State::Ok};
constexpr fuel_scale::State kFuelStates[] = {fuel_scale::State::Off, fuel_scale::State::Silent,
                                             fuel_scale::State::Ok,
                                             fuel_scale::State::Uncalibrated};

constexpr bool states_survive_the_packing() {
  for (supply_voltage::State cdi : kSupplyStates) {
    for (supply_voltage::State servo : kSupplyStates) {
      for (wind_speed::State wind : kWindStates) {
        for (fuel_scale::State fuel : kFuelStates) {
          const uint8_t packed = pack(cdi, servo, wind, fuel);
          if (cdi_of(packed) != cdi || servo_of(packed) != servo) return false;
          if (wind_of(packed) != wind || fuel_of(packed) != fuel) return false;
        }
      }
    }
  }
  return true;
}

constexpr bool unknown_bits_read_as_off() {
  constexpr uint8_t kUnusedSupplyValue = 3;
  constexpr uint8_t kUnusedWindValue = 2;
  return supply_of(kUnusedSupplyValue) == supply_voltage::State::Off &&
         wind_of(static_cast<uint8_t>(kUnusedWindValue << kWindShift)) == wind_speed::State::Off &&
         cdi_of(0) == supply_voltage::State::Off && servo_of(0) == supply_voltage::State::Off &&
         wind_of(0) == wind_speed::State::Off && fuel_of(0) == fuel_scale::State::Off;
}

static_assert(states_survive_the_packing(), "law P1 StatesSurviveThePacking");
static_assert(unknown_bits_read_as_off(), "law P2 UnknownBitsReadAsOff");

}

}
