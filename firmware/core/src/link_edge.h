#pragma once

#include <stdint.h>

#include "link_frame.h"

namespace peerlink {

enum class Reception : uint8_t { Ignored, Adopted, Heard, Apply };

struct EdgeLink {
  uint32_t boot = 0;
  uint32_t control_boot = 0;
  uint32_t adopted_at_ms = 0;
  uint32_t last_command_id = 0;
  uint8_t last_verdict = 0;
  bool heard = false;
  uint32_t last_heard_ms = 0;
};

Reception receive(EdgeLink& edge, const ControlFrame& frame, uint32_t now_ms, uint32_t fresh_ms);

bool alive(const EdgeLink& edge, uint32_t now_ms, uint32_t timeout_ms);

}
