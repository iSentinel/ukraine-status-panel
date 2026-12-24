// Checks for the shared helpers and the real NEPTUN request order.
// METHODS is replaced with code taken from the firmware sources.
#include "usp_outage_area_text.h"
#include "usp_shelly_phase_text.h"
#include "usp_threat_map_order.h"
#include "usp_alert_rows_0_115_103.h"

#include <cassert>
#include <cstdio>
#include <cstring>

#define ESP_LOGW(...) ((void) 0)

static uint32_t now_ms = 1000;
static uint32_t millis() { return now_ms; }
namespace network {
static bool online = true;
static bool is_connected() { return online; }
}  // namespace network

/** Retry gate that closes when a request is answered with code 429. */
struct Gate {
  bool open{true};
  bool ready(uint32_t) const { return open; }
};

class NeptunClient {
 public:
  struct Snapshot { bool fetch_ok{}, alerts_fetch_ok{}; };
  Gate retry_after_gate_{};
  bool alerts_result{true}, threats_result{true};
  bool alerts_limited{false}, threats_limited{false};
  std::string calls;
  bool fetch_alerts_(Snapshot *) {
    calls += "A";
    if (alerts_limited) retry_after_gate_.open = false;
    return alerts_result && !alerts_limited;
  }
  bool fetch_threats_(Snapshot *) {
    calls += "T";
    if (threats_limited) retry_after_gate_.open = false;
    return threats_result && !threats_limited;
  }
  bool fetch_snapshot_(Snapshot *snapshot);
};

METHODS

struct Phase {
  bool valid{false}, meter_error{false}, warning{false};
  float voltage{NAN}, act_power{NAN}, freq{NAN};
};

/** A rate limit on threat details must not cost the regional alerts. */
void alerts_first() {
  NeptunClient limited;
  limited.threats_limited = true;
  NeptunClient::Snapshot result;
  assert(limited.fetch_snapshot_(&result));
  assert(limited.calls == "AT" && result.alerts_fetch_ok && !result.fetch_ok);
  NeptunClient blocked;
  blocked.alerts_limited = true;
  assert(!blocked.fetch_snapshot_(&result));
  assert(blocked.calls == "A");  // Respect the limit: no second request.
  assert(!result.alerts_fetch_ok && !result.fetch_ok);
  network::online = false;
  NeptunClient offline;
  assert(!offline.fetch_snapshot_(&result) && offline.calls.empty());
}

void map_order() {
  std::array<int, 32> regions{};
  regions[3] = 7;
  regions[20] = 7;
  const auto watched = [](int region) { return region == 7; };
  const auto order = usp_threat_map_order::watched_first(regions, 25, watched);
  assert(order.count == 25 && order.index[0] == 3 && order.index[1] == 20);
  assert(order.index[2] == 0 && order.index[24] == 24);
  assert(usp_threat_map_order::watched_first(regions, 0, watched).count == 0);
  assert(usp_threat_map_order::watched_first(regions, 99, watched).count == 32);
  assert(usp_threat_map_order::hidden_note(0, 1).empty());
  assert(usp_threat_map_order::hidden_note(8, 1) == " · ещё 8 не на карте");
}

void shelly_text() {
  using namespace usp_shelly_phase_text;
  const Phase live{true, false, false, 218, 300, 50};
  const Phase dead{true, false, false, 0, 0, NAN};
  const std::array<Phase, 3> phases{live, dead, Phase{}};
  assert(headline(0, live) == "L1 218.0 V · 300 W");
  assert(headline(2, Phase{}) == "L3 -- V");
  assert(detail(phases, 0, false) == "L1 218 · L2 0! · L3 -- V · 50.00 Hz");
  assert(detail(phases, 0, true) == "50.00 Hz");
  assert(detail(phases, 1, true) == "-- Hz");
}

void labels() {
  assert(std::strcmp(usp_outage_area_text::home_title(1),
                     "Отключения · Киев") == 0);
  assert(std::strcmp(usp_outage_area_text::power_title(0),
                     "ГРАФІК · КИЇВ") == 0);
  assert(std::strcmp(usp_outage_area_text::home_title(9),
                     "Outages · Kyiv") == 0);
  int states[25];
  for (int &state : states) state = 1;
  assert(usp_alert_rows::row(states, 25, 0, 1) == "Нет активных тревог");
  states[4] = 0;
  assert(usp_alert_rows::row(states, 25, 0, 1) == "Нет полных данных");
  assert(usp_alert_rows::row(states, 25, 1, 1).empty());
}

int main() {
  alerts_first();
  map_order();
  shelly_text();
  labels();
  std::puts("FIRST_STAGE481_NATIVE=PASS");
}
