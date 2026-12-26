#pragma once

#include "operator_input.h"

namespace operator_input {

struct LeverMap {
  uint16_t idle_mv;
  uint16_t middle_mv;
  uint16_t middle_us;
  uint16_t end_mv;
  uint16_t end_us;
};

constexpr bool valid_lever_map(const LeverMap& map, const KnobVoltage& voltage) {
  return map.idle_mv >= voltage.idle_below_mv && map.idle_mv < map.middle_mv &&
         map.middle_mv < map.end_mv && map.end_mv <= 2700 && map.end_mv < voltage.fault_from_mv &&
         kKnobIdleWidthUs < map.middle_us && map.middle_us < map.end_us &&
         map.end_us <= kKnobFullWidthUs &&
         map.middle_us - kKnobIdleWidthUs <= 2 * (map.middle_mv - map.idle_mv) &&
         map.end_us - map.middle_us <= 2 * (map.end_mv - map.middle_mv);
}

constexpr uint16_t lever_width(uint16_t mv, uint16_t from_mv, uint16_t to_mv,
                               uint16_t from_us, uint16_t to_us) {
  const uint32_t offset = static_cast<uint32_t>(mv - from_mv) * (to_us - from_us);
  return static_cast<uint16_t>(from_us + offset / (to_mv - from_mv));
}

constexpr KnobReading matched_knob(uint16_t mv, const KnobVoltage& voltage, const LeverMap& map) {
  if (mv >= voltage.fault_from_mv || !valid_lever_map(map, voltage)) return {false, 0};
  if (mv <= map.idle_mv) return {true, kKnobIdleWidthUs};
  if (mv >= map.end_mv) return {true, map.end_us};
  if (mv <= map.middle_mv) {
    return {true, lever_width(mv, map.idle_mv, map.middle_mv, kKnobIdleWidthUs, map.middle_us)};
  }
  return {true, lever_width(mv, map.middle_mv, map.end_mv, map.middle_us, map.end_us)};
}

}
