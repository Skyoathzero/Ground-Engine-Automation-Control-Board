#include "link_edge.h"

namespace peerlink {

Reception receive(EdgeLink& edge, const ControlFrame& frame, uint32_t now_ms, uint32_t fresh_ms) {
  const bool fresh = frame.edge_boot == edge.boot && frame.echo_ms <= now_ms &&
                     (now_ms - frame.echo_ms) <= fresh_ms;
  if (!fresh || frame.control_boot == 0) return Reception::Ignored;

  if (frame.control_boot != edge.control_boot) {
    const bool may_adopt = edge.control_boot == 0 || frame.echo_ms > edge.adopted_at_ms;
    if (!may_adopt) return Reception::Ignored;
    edge.control_boot = frame.control_boot;
    edge.adopted_at_ms = now_ms;
    edge.last_command_id = 0;
    edge.last_verdict = 0;
    edge.heard = false;
    return Reception::Adopted;
  }

  if (frame.echo_ms < edge.adopted_at_ms) return Reception::Ignored;

  edge.heard = true;
  edge.last_heard_ms = now_ms;
  if (frame.type == FrameType::Command && frame.command_id > edge.last_command_id) {
    edge.last_command_id = frame.command_id;
    return Reception::Apply;
  }
  return Reception::Heard;
}

bool alive(const EdgeLink& edge, uint32_t now_ms, uint32_t timeout_ms) {
  return edge.heard && (now_ms - edge.last_heard_ms) <= timeout_ms;
}

}
