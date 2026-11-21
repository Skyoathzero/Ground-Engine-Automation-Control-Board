#pragma once

#include <stdint.h>

namespace pulse {

struct Snapshot {
  uint32_t period_us = 0;
  uint32_t last_edge_us = 0;
  uint32_t accepted = 0;
  uint32_t rejected = 0;
};

struct Settings {
  uint32_t reject_below_us = 3000;
  uint32_t timeout_us = 500000;
  uint8_t pulses_per_revolution = 1;
};

bool accept_edge(Snapshot& snapshot, uint32_t now_us, const Settings& settings);

uint32_t rpm(const Snapshot& snapshot, uint32_t now_us, const Settings& settings);

}
