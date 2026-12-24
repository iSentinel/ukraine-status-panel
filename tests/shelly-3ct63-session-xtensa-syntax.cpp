#include "shelly_3ct63_session_stage.h"

static usp_shelly_stage::ThreeCt63Session uninstalled_3ct63;

void future_3ct63_configure(bool ip, bool verified,
                            bool qualified, int phase) {
  uninstalled_3ct63.configure(ip, verified, qualified, true, phase);
}

bool future_3ct63_observe(const char *json, uint32_t tick) {
  return uninstalled_3ct63.observe(
      200, true, true, tick, tick, 15000, json);
}

usp_shelly_stage::SelectedThreePhaseSample future_3ct63_read(
    uint32_t tick) {
  return uninstalled_3ct63.current(tick);
}
