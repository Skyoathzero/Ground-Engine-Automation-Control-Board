#pragma once

#include <stddef.h>
#include <stdint.h>

namespace peerlink {

constexpr uint16_t kMagic = 0xE617;
constexpr uint8_t kVersion = 1;
constexpr size_t kControlFrameSize = 25;
constexpr size_t kTelemetryFrameSize = 57;
constexpr size_t kMaxFrameSize = 64;
static_assert(kControlFrameSize <= kMaxFrameSize, "");
static_assert(kTelemetryFrameSize <= kMaxFrameSize, "");

enum class FrameType : uint8_t { Heartbeat = 1, Command = 2, Telemetry = 3 };

enum BoardCommand : uint8_t {
  BoardRelayCheck = 100,
  BoardRelayOk = 101,
  BoardFeatureOn = 102,
  BoardFeatureOff = 103,
  BoardSave = 104,
  BoardRpmSource = 105,
  BoardCrankLimit = 106,
  BoardRestTime = 107,
  BoardMaxAttempts = 108,
  BoardRpmGuard = 109,
  BoardFuelEmpty = 110,
  BoardFuelWeight = 111,
  BoardFuelFull = 112,
  BoardWindFactor = 113,
  BoardFlowFactor = 114,
  BoardFlowZero = 115,
  BoardFlowMeasured = 116,
};

enum TelemetryFlag : uint8_t {
  FlagIgnition = 1 << 0,
  FlagLatch = 1 << 1,
  FlagLocked = 1 << 2,
  FlagLinkAlive = 1 << 3,
  FlagThrottleOpen = 1 << 4,
  FlagButton = 1 << 5,
  FlagRpmGuard = 1 << 6,
};

enum FeatureBit : uint8_t {
  FeatureIgnition = 1 << 0,
  FeatureStarter = 1 << 1,
  FeatureServo = 1 << 2,
  FeatureRpm = 1 << 3,
  FeatureButton = 1 << 4,
  FeatureKnob = 1 << 5,
  FeatureLed = 1 << 6,
  FeatureLink = 1 << 7,
};

struct ControlFrame {
  FrameType type = FrameType::Heartbeat;
  uint32_t control_boot = 0;
  uint32_t edge_boot = 0;
  uint32_t echo_ms = 0;
  uint32_t command_id = 0;
  uint8_t kind = 0;
  uint16_t value = 0;
};

struct TelemetryFrame {
  uint32_t edge_boot = 0;
  uint32_t tick_ms = 0;
  uint32_t control_boot = 0;
  uint32_t last_command_id = 0;
  uint8_t last_verdict = 0;
  uint32_t rpm = 0;
  uint16_t throttle_us = 0;
  uint8_t flags = 0;
  uint8_t starter = 0;
  uint8_t attempts = 0;
  uint8_t ignition_owner = 0;
  uint8_t band = 0;
  uint8_t features = 0;
  uint16_t rest_left_ds = 0;
  uint8_t temp_state = 0;
  uint16_t temp_quarter_c = 0;
  uint16_t pulses = 0;
  uint8_t sensor_states = 0;
  uint16_t cdi_mv = 0;
  uint16_t servo_mv = 0;
  uint16_t wind_cm_s = 0;
  uint16_t fuel_grams = 0;
  uint8_t fuel_percent = 0;
  uint8_t flow_state = 0;
  uint16_t flow_ml_min = 0;
  uint16_t flow_used_ml = 0;
};

uint16_t crc16(const uint8_t* bytes, size_t length);

size_t encode(const ControlFrame& frame, uint8_t* out);

size_t encode(const TelemetryFrame& frame, uint8_t* out);

bool decode(const uint8_t* bytes, size_t length, ControlFrame& frame);

bool decode(const uint8_t* bytes, size_t length, TelemetryFrame& frame);

}
