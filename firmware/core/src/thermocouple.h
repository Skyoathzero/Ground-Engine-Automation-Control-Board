#pragma once

#include <stdint.h>

namespace thermocouple {

enum class State : uint8_t { None, Ok, Open, Stale };

struct Settings {
  uint32_t read_every_ms = 250;
  uint32_t stale_after_ms = 1000;
};

struct Sample {
  bool taken = false;
  uint16_t word = 0;
  uint32_t taken_ms = 0;
};

struct Reading {
  State state = State::None;
  uint16_t quarter_c = 0;
};

bool read_due(const Sample& sample, uint32_t now_ms, const Settings& settings);
Reading interpret(const Sample& sample, uint32_t now_ms, const Settings& settings);
const char* state_text(State state);

}
