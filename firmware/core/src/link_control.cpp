#include "link_control.h"

namespace peerlink {

namespace {

ControlFrame command_frame(const ControlLink& control) {
  ControlFrame frame;
  frame.type = FrameType::Command;
  frame.control_boot = control.boot;
  frame.edge_boot = control.edge_boot;
  frame.echo_ms = control.edge_tick_ms;
  frame.command_id = control.pending_id;
  frame.kind = control.pending_kind;
  frame.value = control.pending_value;
  return frame;
}

}

CommandResult hear(ControlLink& control, const TelemetryFrame& frame, uint32_t now_ms) {
  if (!control.heard || control.edge_boot != frame.edge_boot ||
      frame.tick_ms > control.edge_tick_ms) {
    control.heard = true;
    control.edge_boot = frame.edge_boot;
    control.edge_tick_ms = frame.tick_ms;
  }
  control.heard_at_ms = now_ms;

  CommandResult result;
  const bool acked = control.pending && frame.control_boot == control.boot &&
                     frame.last_command_id == control.pending_id;
  if (acked) {
    result.outcome = Outcome::Acked;
    result.id = control.pending_id;
    result.kind = control.pending_kind;
    result.verdict = frame.last_verdict;
    control.pending = false;
  }
  return result;
}

bool issue(ControlLink& control, uint8_t kind, uint16_t value, uint32_t now_ms, ControlFrame& out) {
  if (!control.heard) return false;
  control.pending = true;
  control.pending_id = control.next_id;
  control.next_id += 1;
  control.pending_kind = kind;
  control.pending_value = value;
  control.pending_issued_ms = now_ms;
  control.pending_last_send_ms = now_ms;
  control.pending_edge_boot = control.edge_boot;
  out = command_frame(control);
  return true;
}

bool resend_due(ControlLink& control, uint32_t now_ms, const Timing& timing, ControlFrame& out) {
  if (!control.pending || !control.heard) return false;
  if (control.edge_boot != control.pending_edge_boot) return false;
  if ((now_ms - control.pending_issued_ms) > timing.resend_window_ms) return false;
  if ((now_ms - control.pending_last_send_ms) < timing.resend_every_ms) return false;
  control.pending_last_send_ms = now_ms;
  out = command_frame(control);
  return true;
}

CommandResult give_up_due(ControlLink& control, uint32_t now_ms, const Timing& timing) {
  CommandResult result;
  if (!control.pending) return result;
  if ((now_ms - control.pending_issued_ms) <= timing.resend_window_ms) return result;
  if ((now_ms - control.pending_last_send_ms) <= timing.fresh_ms + timing.give_up_guard_ms) {
    return result;
  }
  result.outcome = Outcome::NoAnswer;
  result.id = control.pending_id;
  result.kind = control.pending_kind;
  control.pending = false;
  return result;
}

bool heartbeat(const ControlLink& control, ControlFrame& out) {
  if (!control.heard) return false;
  out = ControlFrame{};
  out.type = FrameType::Heartbeat;
  out.control_boot = control.boot;
  out.edge_boot = control.edge_boot;
  out.echo_ms = control.edge_tick_ms;
  return true;
}

bool alive(const ControlLink& control, uint32_t now_ms, const Timing& timing) {
  return control.heard && (now_ms - control.heard_at_ms) <= timing.alive_timeout_ms;
}

}
