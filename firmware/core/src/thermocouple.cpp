#include "thermocouple.h"

namespace thermocouple {

namespace {

constexpr uint16_t kBitDummy = 0x8000u;
constexpr uint16_t kBitOpen = 0x0004u;
constexpr uint16_t kBitDeviceId = 0x0002u;
constexpr uint16_t kTemperatureShift = 3;
constexpr uint16_t kTemperatureMask = 0x0FFFu;

bool bad_word(uint16_t word) {
  return (word >> 1) == 0 || (word & kBitDummy) != 0 || (word & kBitDeviceId) != 0;
}

}

bool read_due(const Sample& sample, uint32_t now_ms, const Settings& settings) {
  return !sample.taken || (now_ms - sample.taken_ms) >= settings.read_every_ms;
}

Reading interpret(const Sample& sample, uint32_t now_ms, const Settings& settings) {
  if (!sample.taken) return Reading{State::None, 0};
  if (bad_word(sample.word)) return Reading{State::None, 0};
  if ((sample.word & kBitOpen) != 0) return Reading{State::Open, 0};
  if ((now_ms - sample.taken_ms) > settings.stale_after_ms) return Reading{State::Stale, 0};
  const uint16_t quarter_c =
      static_cast<uint16_t>((sample.word >> kTemperatureShift) & kTemperatureMask);
  return Reading{State::Ok, quarter_c};
}

const char* state_text(State state) {
  switch (state) {
    case State::None: return "none";
    case State::Ok: return "ok";
    case State::Open: return "open";
    case State::Stale: return "stale";
  }
  return "?";
}

}
