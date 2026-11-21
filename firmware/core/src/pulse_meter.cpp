#include "pulse_meter.h"

namespace pulse {

bool accept_edge(Snapshot& snapshot, uint32_t now_us, const Settings& settings) {
  const uint32_t since_last_us = now_us - snapshot.last_edge_us;
  if (snapshot.accepted > 0 && since_last_us < settings.reject_below_us) {
    snapshot.rejected += 1;
    return false;
  }
  snapshot.period_us = snapshot.accepted > 0 ? since_last_us : 0;
  snapshot.last_edge_us = now_us;
  snapshot.accepted += 1;
  return true;
}

uint32_t rpm(const Snapshot& snapshot, uint32_t now_us, const Settings& settings) {
  if (snapshot.accepted < 2 || snapshot.period_us == 0) return 0;
  const uint32_t since_last_us = now_us - snapshot.last_edge_us;
  if (since_last_us >= settings.timeout_us) return 0;
  if (snapshot.period_us >= settings.timeout_us) return 0;
  const uint32_t effective_us =
      since_last_us > snapshot.period_us ? since_last_us : snapshot.period_us;
  const uint32_t per_revolution_us = effective_us * settings.pulses_per_revolution;
  return 60000000u / per_revolution_us;
}

}
