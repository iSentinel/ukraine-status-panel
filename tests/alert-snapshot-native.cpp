// What the panel shows when the alert services fail one after another.
// The functions of the client are copied from neptun_client.cpp by
// alert-snapshot-native.py; only the requests are replaced here.
#include "alert_sources.h"
#include "neptun_threat_parser.h"
#include "usp_alert_source_policy.h"
#include "usp_http_retry_after.h"

#include <atomic>
#include <cassert>
#include <cstdio>

#define ESP_LOGI(tag, ...) static_cast<void>(tag)
#define ESP_LOGW(tag, ...) static_cast<void>(tag)

namespace esphome::usp_neptun {

static const char *const TAG = "test";
static constexpr uint16_t KYIV_REGION = 31;
static uint32_t now_ms = 0;
static uint32_t millis() { return now_ms; }

/// The services: the test sets how each one answers.
struct OfficialAlertsClient {
  FetchEnd regions = FetchEnd::OK, kyiv = FetchEnd::OK;
  AlertScanResult list{};
  int kyiv_level = 0;
  FetchEnd fetch_regions(AlertScanResult *result) {
    if (this->regions == FetchEnd::OK) *result = this->list;
    return this->regions;
  }
  FetchEnd fetch_kyiv(int *level) {
    if (this->kyiv == FetchEnd::OK) *level = this->kyiv_level;
    return this->kyiv;
  }
};

struct NeptunClient {
SNAPSHOT
  FetchEnd fetch_neptun_alerts_(AlertScanResult *list) {
    if (this->neptun == FetchEnd::OK) *list = this->official_alerts_.list;
    return this->neptun;
  }
  FetchEnd fetch_alert_list_(AlertScanResult *list, ListServer *server);
  int fetch_kyiv_level_();
  void store_list_(const AlertScanResult &list, ListServer server,
                   Snapshot *snapshot);
  void store_kyiv_(int level, bool direct, bool list_ok, Snapshot *snapshot);
  bool fetch_alerts_(Snapshot *snapshot);

  FetchEnd neptun = FetchEnd::OK;
  OfficialAlertsClient official_alerts_{};
  SirenRest siren_rest_{};
  ServerChange server_change_{};
  KyivCity kyiv_city_{};
  std::atomic<bool> kyiv_city_wanted_{true};
  uint32_t stale_after_ms_{120000};
  bool https_gate_busy_during_request_{false};
};

METHODS
}  // namespace esphome::usp_neptun

using namespace esphome::usp_neptun;
namespace source = usp_alert_source;

constexpr uint32_t TIMEOUT_MS = 120000;
constexpr uint16_t KYIV = 31, ODESA = 18, LVIV = 27;
constexpr uint8_t UNKNOWN = 0, CLEAR = 1, YELLOW = 8, RED = 16;

struct Panel {
  NeptunClient client;
  NeptunClient::Snapshot snapshot;

  /// One cycle of the client, 20 seconds after the last one.
  bool cycle() {
    now_ms += 20000;
    return this->client.fetch_alerts_(&this->snapshot);
  }
  void fail_lists() {
    this->client.official_alerts_.regions = FetchEnd::FAILED;
    this->client.neptun = FetchEnd::FAILED;
  }
  /// What the strip of the chosen region gets.
  source::Selected selected(uint16_t region) const {
    source::Policy policy;
    policy.choose(this->frame(), now_ms, TIMEOUT_MS);
    return source::selected_for(policy, this->snapshot, region, now_ms,
                                TIMEOUT_MS, region_alert_index);
  }
  source::Frame frame() const {
    return source::neptun_frame(this->snapshot, now_ms, TIMEOUT_MS,
                                region_alert_index);
  }
  uint8_t on_map(uint16_t region) const {
    const auto frame = this->frame();
    for (size_t i = 0; i < frame.states.size(); ++i)
      if (usp_alert_rows::region_id_for_index(i) == region)
        return frame.valid ? frame.states[i] : UNKNOWN;
    assert(false);
    return UNKNOWN;
  }
};

size_t slot(uint16_t region) {
  return static_cast<size_t>(region_alert_index(region));
}

/// The list of the country gets old while Kyiv Digital goes on answering.
void only_kyiv_answers() {
  Panel panel;
  panel.client.official_alerts_.list.levels[slot(ODESA)] = 2;
  assert(panel.cycle());
  assert(panel.on_map(ODESA) == RED && panel.on_map(LVIV) == CLEAR);
  panel.fail_lists();
  for (int minute = 0; minute < 10; ++minute)
    for (int step = 0; step < 3; ++step) assert(panel.cycle());
  // Neither the old alert nor the old "no alert" is shown as the present.
  for (uint16_t region : {ODESA, LVIV}) {
    assert(panel.on_map(region) == UNKNOWN);
    assert(!panel.selected(region).supported);
  }
  assert(panel.frame().valid && panel.frame().partial);
  const auto kyiv = panel.selected(KYIV);
  assert(kyiv.valid && kyiv.supported && kyiv.state == CLEAR);
  assert(panel.snapshot.alert_server == ListServer::KYIV);

  // Kyiv Digital reports an alert and then fails too.
  panel.client.official_alerts_.kyiv_level = 1;
  assert(panel.cycle() && panel.selected(KYIV).state == YELLOW);
  panel.client.official_alerts_.kyiv = FetchEnd::FAILED;
  const uint32_t last_answer = now_ms;
  while (now_ms - last_answer < TIMEOUT_MS - 20000) {
    assert(!panel.cycle());
    assert(panel.selected(KYIV).state == YELLOW);
    assert(!panel.selected(ODESA).supported);
  }
  assert(!panel.cycle());
  assert(!panel.frame().valid && !panel.selected(KYIV).valid);
  assert(!panel.selected(ODESA).valid);

  // The list is back: everything is known again.
  panel.client.neptun = FetchEnd::OK;
  assert(panel.cycle() && panel.on_map(LVIV) == CLEAR);
  assert(panel.snapshot.alert_server == ListServer::NEPTUN);
}

/// A quiet Kyiv is not confirmed any more as soon as its service is silent.
void quiet_kyiv_becomes_unknown() {
  Panel panel;
  panel.fail_lists();
  assert(panel.cycle() && panel.selected(KYIV).state == CLEAR);
  assert(!panel.selected(LVIV).supported);
  panel.client.official_alerts_.kyiv = FetchEnd::FAILED;
  assert(!panel.cycle() && !panel.selected(KYIV).supported);
}

/// Kyiv alone must not make the list of the country look younger.
void kyiv_does_not_renew_the_list() {
  Panel panel;
  assert(panel.cycle());
  const uint32_t list_at = now_ms;
  panel.fail_lists();
  while (now_ms - list_at < TIMEOUT_MS - 20000) {
    assert(panel.cycle());
    assert(panel.on_map(LVIV) == CLEAR);
    assert(panel.snapshot.alerts_received_ms == list_at);
  }
  // From this moment the country is unknown, without a gap in between.
  for (int step = 0; step < 3; ++step) {
    panel.cycle();
    assert(panel.on_map(LVIV) == UNKNOWN);
    assert(!panel.selected(LVIV).supported);
    assert(panel.selected(KYIV).state == CLEAR);
  }
}

/// Without Kyiv Digital the list goes on for the city.
void list_stands_in_for_kyiv() {
  Panel panel;
  panel.client.official_alerts_.kyiv = FetchEnd::FAILED;
  assert(panel.cycle() && panel.selected(KYIV).state == CLEAR);
  panel.client.official_alerts_.list.levels[slot(KYIV)] = 2;
  assert(panel.cycle() && panel.selected(KYIV).state == RED);
}

int main() {
  only_kyiv_answers();
  quiet_kyiv_becomes_unknown();
  kyiv_does_not_renew_the_list();
  list_stands_in_for_kyiv();
  std::puts("ALERT_SNAPSHOT_NATIVE=PASS services fail one after another");
}
