#include "fuel_client.h"
#include "fuel_regions.h"
#include "fuel_table_scanner.h"

#include "esphome/components/network/util.h"
#include "esphome/components/usp_weather/network_gate.h"
#include "esphome/core/defines.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

#include "esp_heap_caps.h"
#include "esp_http_client.h"
#include "freertos/idf_additions.h"
#if CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
#include "esp_crt_bundle.h"
#endif

#include <cstdio>
#include <cstring>
#include <memory>

namespace esphome::usp_fuel {

static const char *const TAG = "usp.fuel";
static constexpr char URL_FORMAT[] =
    "https://index.minfin.com.ua/ua/markets/fuel/reg/%s/";
static constexpr char USER_AGENT[] =
    "UkraineStatusPanel/" ESPHOME_PROJECT_VERSION;

namespace {

bool time_reached(uint32_t now, uint32_t target) {
  return static_cast<int32_t>(now - target) >= 0;
}

// One page being read, and whether it was dropped for an alert update.
struct Download {
  FuelTableScanner scanner;
  bool interrupted{false};
};

// Pass every received piece of the page to the table reader.
esp_err_t feed_scanner(esp_http_client_event_t *event) {
  auto *download = static_cast<Download *>(event->user_data);
  if (download == nullptr || event->event_id != HTTP_EVENT_ON_DATA ||
      event->data_len <= 0)
    return ESP_OK;
  auto &scanner = download->scanner;
  scanner.feed(static_cast<const char *>(event->data), event->data_len);
  // Stop downloading once the table is read or the page is too large.
  if (scanner.overflow() || scanner.complete()) return ESP_FAIL;
  // The page takes several seconds; air alerts must not wait for it.
  download->interrupted = usp_network::https_critical_waiters().load(
      std::memory_order_acquire) != 0;
  return download->interrupted ? ESP_FAIL : ESP_OK;
}

// Settings of one HTTPS request. The connection is closed afterwards so
// its memory returns to the alert and weather clients.
esp_http_client_config_t request_config(const char *url, Download *download) {
  esp_http_client_config_t config = {};
  config.url = url;
  config.method = HTTP_METHOD_GET;
  config.timeout_ms = 10000;
  config.user_agent = USER_AGENT;
  config.event_handler = feed_scanner;
  config.user_data = download;
  config.buffer_size = 2048;
  config.buffer_size_tx = 1024;
#if CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
  config.crt_bundle_attach = esp_crt_bundle_attach;
#endif
  return config;
}

}  // namespace

void FuelClient::setup() {
  this->next_refresh_ms_.store(millis() + this->initial_delay_ms_);
  // Keep the task stack in PSRAM: internal memory is needed for TLS.
  // The TLS handshake needs the same stack size as the NEPTUN worker;
  // 6144 bytes overflowed on the panel.
  const BaseType_t result = xTaskCreatePinnedToCoreWithCaps(
      worker_entry, "usp_fuel", 10240, this, 1, &this->worker_task_, 0,
      MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (result != pdPASS) {
    this->worker_task_ = nullptr;
    this->mark_failed();
    ESP_LOGE(TAG, "Fuel price worker could not start");
  }
}

void FuelClient::loop() {
  if (this->update_pending_.exchange(false)) this->update_trigger_.trigger();
}

void FuelClient::dump_config() {
  ESP_LOGCONFIG(TAG, "Fuel prices (Minfin)");
  ESP_LOGCONFIG(TAG, "  Refresh: %lu ms",
                static_cast<unsigned long>(this->refresh_interval_ms_));
  ESP_LOGCONFIG(TAG, "  Worker: %s", YESNO(this->worker_task_ != nullptr));
}

void FuelClient::set_region(uint16_t region_id) {
  const uint16_t old_region = this->region_id_.exchange(region_id);
  if (old_region == region_id) return;
  {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    this->snapshot_ = Snapshot{};
    this->snapshot_.region_id = region_id;
  }
  ESP_LOGI(TAG, "Fuel region changed to %u", static_cast<unsigned>(region_id));
  this->update_pending_.store(true);
  // At start-up the first download waits for the start-up delay; a region
  // chosen later by the user is downloaded right away.
  if (old_region != 0) this->request_refresh();
}

void FuelClient::request_refresh() { this->refresh_requested_.store(true); }

FuelClient::Snapshot FuelClient::snapshot() const {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  return this->snapshot_;
}

void FuelClient::worker_entry(void *argument) {
  static_cast<FuelClient *>(argument)->worker_loop();
}

void FuelClient::worker_loop() {
  while (true) {
    const bool manual = this->refresh_requested_.exchange(false);
    if (manual || time_reached(millis(), this->next_refresh_ms_.load()))
      this->process_request_();
    vTaskDelay(pdMS_TO_TICKS(1000));
  }
}

void FuelClient::process_request_() {
  const uint16_t region_id = this->region_id_.load();
  FuelTable table;
  const Fetch result = region_id == 0 ? Fetch::NO_PAGE
                                      : this->fetch_(region_id, &table);
  if (result == Fetch::GATE_BUSY &&
      ++this->interruptions_ < MAX_INTERRUPTIONS) {
    this->schedule_(GATE_BUSY_RETRY_MS);
    return;
  }
  this->interruptions_ = 0;
  if (result == Fetch::OK) {
    this->store_(region_id, table);
  } else {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    this->snapshot_.fetch_ok = false;
    this->snapshot_.supported = result != Fetch::NO_PAGE;
  }
  this->schedule_(result == Fetch::FAILED || result == Fetch::GATE_BUSY
                      ? RETRY_MS : this->refresh_interval_ms_);
  this->update_pending_.store(true);
}

FuelClient::Fetch FuelClient::fetch_(uint16_t region_id, FuelTable *table) {
  const char *slug = region_slug(region_id);
  if (slug == nullptr) return Fetch::NO_PAGE;
  if (!network::is_connected()) return Fetch::FAILED;
  usp_network::HttpsTransaction gate(
      "fuel.minfin", usp_network::HttpsPriority::BACKGROUND, 8000);
  if (!gate.acquired()) return Fetch::GATE_BUSY;
  char url[96];
  std::snprintf(url, sizeof(url), URL_FORMAT, slug);
  // The reader holds about 2 KB of tables; keep it off the task stack.
  auto download = std::make_unique<Download>();
  const auto &scanner = download->scanner;
  const auto config = request_config(url, download.get());
  esp_http_client_handle_t client = esp_http_client_init(&config);
  if (client == nullptr) return Fetch::FAILED;
  esp_http_client_set_header(client, "Accept", "text/html");
  esp_http_client_set_header(client, "Accept-Encoding", "identity");
  const esp_err_t error = esp_http_client_perform(client);
  const int status = esp_http_client_get_status_code(client);
  esp_http_client_cleanup(client);
  // The download is stopped on purpose once the table is complete.
  if (download->interrupted) {
    ESP_LOGI(TAG, "Fuel download stopped: air alerts need the network");
    return Fetch::GATE_BUSY;
  }
  const bool ok = scanner.complete() && status == 200;
  ESP_LOGI(TAG, "Fuel %s status=%d err=%s bytes=%lu rows=%u ok=%s", slug,
           status, esp_err_to_name(error),
           static_cast<unsigned long>(scanner.bytes()),
           static_cast<unsigned>(scanner.table().count), YESNO(ok));
  if (!ok) return Fetch::FAILED;
  *table = scanner.table();
  return Fetch::OK;
}

void FuelClient::store_(uint16_t region_id, const FuelTable &table) {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  Snapshot &state = this->snapshot_;
  if (state.region_id != region_id) return;  // The region changed meanwhile.
  // Keep the table of the previous date to show how prices changed.
  if (state.valid && std::strcmp(state.current.date, table.date) != 0) {
    state.previous = state.current;
    state.has_previous = true;
  }
  state.current = table;
  state.valid = state.fetch_ok = state.supported = true;
  state.received_ms = millis();
}

void FuelClient::schedule_(uint32_t delay_ms) {
  this->next_refresh_ms_.store(millis() + delay_ms);
}

}  // namespace esphome::usp_fuel
