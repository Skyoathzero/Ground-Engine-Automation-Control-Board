#include "link_frame.h"

namespace peerlink {

namespace {

struct Writer {
  uint8_t* out;
  size_t at = 0;

  void u8(uint8_t value) { out[at++] = value; }

  void u16(uint16_t value) {
    u8(static_cast<uint8_t>(value & 0xFF));
    u8(static_cast<uint8_t>(value >> 8));
  }

  void u32(uint32_t value) {
    u16(static_cast<uint16_t>(value & 0xFFFF));
    u16(static_cast<uint16_t>(value >> 16));
  }
};

struct Reader {
  const uint8_t* in;
  size_t at = 0;

  uint8_t u8() { return in[at++]; }

  uint16_t u16() {
    const uint16_t low = u8();
    const uint16_t high = u8();
    return static_cast<uint16_t>(low | (high << 8));
  }

  uint32_t u32() {
    const uint32_t low = u16();
    const uint32_t high = u16();
    return low | (high << 16);
  }
};

void write_header(Writer& writer, FrameType type) {
  writer.u16(kMagic);
  writer.u8(kVersion);
  writer.u8(static_cast<uint8_t>(type));
}

bool header_and_crc_ok(const uint8_t* bytes, size_t length, size_t expected_length) {
  if (length != expected_length) return false;
  Reader reader{bytes};
  if (reader.u16() != kMagic) return false;
  if (reader.u8() != kVersion) return false;
  Reader tail{bytes + length - 2};
  return tail.u16() == crc16(bytes, length - 2);
}

}

uint16_t crc16(const uint8_t* bytes, size_t length) {
  uint16_t crc = 0xFFFF;
  for (size_t index = 0; index < length; ++index) {
    crc = static_cast<uint16_t>(crc ^ (static_cast<uint16_t>(bytes[index]) << 8));
    for (int bit = 0; bit < 8; ++bit) {
      crc = (crc & 0x8000) ? static_cast<uint16_t>((crc << 1) ^ 0x1021)
                           : static_cast<uint16_t>(crc << 1);
    }
  }
  return crc;
}

size_t encode(const ControlFrame& frame, uint8_t* out) {
  Writer writer{out};
  write_header(writer, frame.type);
  writer.u32(frame.control_boot);
  writer.u32(frame.edge_boot);
  writer.u32(frame.echo_ms);
  writer.u32(frame.command_id);
  writer.u8(frame.kind);
  writer.u16(frame.value);
  writer.u16(crc16(out, writer.at));
  return writer.at;
}

size_t encode(const TelemetryFrame& frame, uint8_t* out) {
  Writer writer{out};
  write_header(writer, FrameType::Telemetry);
  writer.u32(frame.edge_boot);
  writer.u32(frame.tick_ms);
  writer.u32(frame.control_boot);
  writer.u32(frame.last_command_id);
  writer.u8(frame.last_verdict);
  writer.u32(frame.rpm);
  writer.u16(frame.throttle_us);
  writer.u8(frame.flags);
  writer.u8(frame.starter);
  writer.u8(frame.attempts);
  writer.u8(frame.ignition_owner);
  writer.u8(frame.band);
  writer.u8(frame.features);
  writer.u16(frame.rest_left_ds);
  writer.u8(frame.temp_state);
  writer.u16(frame.temp_quarter_c);
  writer.u16(frame.pulses);
  writer.u8(frame.sensor_states);
  writer.u16(frame.cdi_mv);
  writer.u16(frame.servo_mv);
  writer.u16(frame.wind_cm_s);
  writer.u16(frame.fuel_grams);
  writer.u8(frame.fuel_percent);
  writer.u8(frame.flow_state);
  writer.u16(frame.flow_ml_min);
  writer.u16(frame.flow_used_ml);
  writer.u16(crc16(out, writer.at));
  return writer.at;
}

bool decode(const uint8_t* bytes, size_t length, ControlFrame& frame) {
  if (!header_and_crc_ok(bytes, length, kControlFrameSize)) return false;
  Reader reader{bytes};
  reader.u16();
  reader.u8();
  const uint8_t type = reader.u8();
  if (type != static_cast<uint8_t>(FrameType::Heartbeat) &&
      type != static_cast<uint8_t>(FrameType::Command)) {
    return false;
  }
  frame.type = static_cast<FrameType>(type);
  frame.control_boot = reader.u32();
  frame.edge_boot = reader.u32();
  frame.echo_ms = reader.u32();
  frame.command_id = reader.u32();
  frame.kind = reader.u8();
  frame.value = reader.u16();
  return true;
}

bool decode(const uint8_t* bytes, size_t length, TelemetryFrame& frame) {
  if (!header_and_crc_ok(bytes, length, kTelemetryFrameSize)) return false;
  Reader reader{bytes};
  reader.u16();
  reader.u8();
  if (reader.u8() != static_cast<uint8_t>(FrameType::Telemetry)) return false;
  frame.edge_boot = reader.u32();
  frame.tick_ms = reader.u32();
  frame.control_boot = reader.u32();
  frame.last_command_id = reader.u32();
  frame.last_verdict = reader.u8();
  frame.rpm = reader.u32();
  frame.throttle_us = reader.u16();
  frame.flags = reader.u8();
  frame.starter = reader.u8();
  frame.attempts = reader.u8();
  frame.ignition_owner = reader.u8();
  frame.band = reader.u8();
  frame.features = reader.u8();
  frame.rest_left_ds = reader.u16();
  frame.temp_state = reader.u8();
  frame.temp_quarter_c = reader.u16();
  frame.pulses = reader.u16();
  frame.sensor_states = reader.u8();
  frame.cdi_mv = reader.u16();
  frame.servo_mv = reader.u16();
  frame.wind_cm_s = reader.u16();
  frame.fuel_grams = reader.u16();
  frame.fuel_percent = reader.u8();
  frame.flow_state = reader.u8();
  frame.flow_ml_min = reader.u16();
  frame.flow_used_ml = reader.u16();
  return true;
}

}
