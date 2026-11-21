#pragma once

#include <stdint.h>

#include "link_frame.h"

namespace peerlink {

enum class Outcome : uint8_t { None, Acked, NoAnswer };

struct CommandResult {
  Outcome outcome = Outcome::None;
  uint32_t id = 0;
  uint8_t kind = 0;
  uint8_t verdict = 0;
};

struct ControlLink {
  uint32_t boot = 0;
  uint32_t next_id = 1;
  bool pending = false;
  uint32_t pending_id = 0;
  uint8_t pending_kind = 0;
  uint16_t pending_value = 0;
  uint32_t pending_issued_ms = 0;
  uint32_t pending_last_send_ms = 0;
  uint32_t pending_edge_boot = 0;
  bool heard = false;
  uint32_t edge_boot = 0;
  uint32_t edge_tick_ms = 0;
  uint32_t heard_at_ms = 0;
};

struct Timing {
  uint32_t fresh_ms = 500;
  uint32_t resend_every_ms = 80;
  uint32_t resend_window_ms = 400;
  uint32_t give_up_guard_ms = 100;
  uint32_t alive_timeout_ms = 1000;
};

CommandResult hear(ControlLink& control, const TelemetryFrame& frame, uint32_t now_ms);

bool issue(ControlLink& control, uint8_t kind, uint16_t value, uint32_t now_ms, ControlFrame& out);

bool resend_due(ControlLink& control, uint32_t now_ms, const Timing& timing, ControlFrame& out);

CommandResult give_up_due(ControlLink& control, uint32_t now_ms, const Timing& timing);

bool heartbeat(const ControlLink& control, ControlFrame& out);

bool alive(const ControlLink& control, uint32_t now_ms, const Timing& timing);

}
