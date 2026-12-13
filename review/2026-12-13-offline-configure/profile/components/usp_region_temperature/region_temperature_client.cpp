#include "region_temperature_client.h"

#include "esphome/components/json/json_util.h"
#include "esphome/components/network/util.h"
#include "esphome/components/usp_weather/network_gate.h"
#include "esphome/core/defines.h"
#include "esphome/core/log.h"

#include "esp_heap_caps.h"
#include "esp_http_client.h"
#if CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
#include "esp_crt_bundle.h"
#endif

#include <cstdio>
#include <cstring>

namespace esphome::usp_region_temperature {

static const char *const TAG = "usp.region.temp";
static constexpr size_t MAX_HTTP_BODY = 4096;
static constexpr char USER_AGENT[] = "UkraineStatusPanel/" ESPHOME_PROJECT_VERSION;

namespace {

struct HttpBodyCollector {
  char *body{nullptr};
  size_t capacity{0};
  size_t size{0};
  bool overflow{false};
};

esp_err_t collect_http_body(esp_http_client_event_t *event) {
  auto *collector = static_cast<HttpBodyCollector *>(event->user_data);
  if (collector == nullptr || event->event_id != HTTP_EVENT_ON_DATA ||
      event->data_len <= 0) return ESP_OK;
  const size_t length = static_cast<size_t>(event->data_len);
  if (collector->body == nullptr || length > collector->capacity - collector->size) {
    collector->overflow = true;
    return ESP_FAIL;
  }
  std::memcpy(collector->body + collector->size, event->data, length);
  collector->size += length;
  return ESP_OK;
}

bool time_reached(uint32_t now, uint32_t target) {
  return static_cast<int32_t>(now - target) >= 0;
}

}  // namespace

void RegionTemperatureClient::setup() {
  this->next_refresh_ms_ = millis() + this->initial_delay_ms_;
  const BaseType_t result = xTaskCreatePinnedToCoreWithCaps(
      worker_entry, "usp_region_temp", 12288, this, 1, &this->worker_task_, 0,
      MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (result == pdPASS) {
    ESP_LOGI(TAG, "Regional temperature worker started");
    return;
  }
  this->worker_task_ = nullptr;
  this->mark_failed();
  ESP_LOGE(TAG, "Regional temperature worker could not start");
}

void RegionTemperatureClient::loop() {
  if (this->update_pending_.exchange(false)) this->update_trigger_.trigger();
  const bool stale = this->is_stale_(this->snapshot());
  if (stale == this->last_stale_state_) return;
  this->last_stale_state_ = stale;
  this->update_trigger_.trigger();
  ESP_LOGI(TAG, "Regional temperature stale=%s", YESNO(stale));
}

void RegionTemperatureClient::dump_config() {
  ESP_LOGCONFIG(TAG, "Open-Meteo Regional Temperature Client");
  ESP_LOGCONFIG(TAG, "  Refresh: %lu ms", static_cast<unsigned long>(this->refresh_interval_ms_));
  ESP_LOGCONFIG(TAG, "  Stale after: %lu ms", static_cast<unsigned long>(this->stale_after_ms_));
  ESP_LOGCONFIG(TAG, "  Worker: %s", YESNO(this->worker_task_ != nullptr));
}

bool RegionTemperatureClient::set_region(uint16_t region_id) {
  if (reference_point(region_id) == nullptr) return false;
  std::lock_guard<std::mutex> lock(this->request_mutex_);
  if (this->selected_region_id_ != region_id) {
    this->selected_region_id_ = region_id;
    ++this->request_generation_;
  }
  this->refresh_requested_.store(true, std::memory_order_release);
  return true;
}

void RegionTemperatureClient::request_refresh() {
  this->refresh_requested_.store(true, std::memory_order_release);
}

RegionTemperatureClient::Snapshot RegionTemperatureClient::snapshot() const {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  Snapshot result = this->snapshot_;
  result.stale = this->is_stale_(result);
  return result;
}

void RegionTemperatureClient::worker_entry(void *argument) {
  auto *client = static_cast<RegionTemperatureClient *>(argument);
  client->worker_loop();
  vTaskDelete(nullptr);
}

void RegionTemperatureClient::worker_loop() {
  while (!this->stop_worker_.load(std::memory_order_acquire)) {
    const uint32_t now = millis();
    const bool requested = this->refresh_requested_.load(std::memory_order_acquire);
    if (requested || time_reached(now, this->next_refresh_ms_)) {
      this->refresh_requested_.store(false, std::memory_order_release);
      this->process_request();
    }
    vTaskDelay(pdMS_TO_TICKS(250));
  }
}

RegionTemperatureClient::Request RegionTemperatureClient::request_copy_() const {
  std::lock_guard<std::mutex> lock(this->request_mutex_);
  return {this->selected_region_id_, this->request_generation_};
}

void RegionTemperatureClient::process_request() {
  const Request request = this->request_copy_();
  const auto *point = reference_point(request.region_id);
  if (point == nullptr) return;
  char *body = static_cast<char *>(heap_caps_malloc(
      MAX_HTTP_BODY, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  size_t length = 0;
  Snapshot next{};
  const bool fetched = body != nullptr &&
      this->fetch_json_(this->build_url_(*point), body, MAX_HTTP_BODY, &length);
  const bool parsed = fetched && this->parse_response_(body, length, &next);
  if (body != nullptr) heap_caps_free(body);
  if (parsed) this->publish_(request, next);
  else this->mark_fetch_failed_(request);
  this->next_refresh_ms_ = millis() + (parsed ? this->refresh_interval_ms_ : 60000U);
}

bool RegionTemperatureClient::fetch_json_(
    const std::string &url, char *body, size_t capacity, size_t *length) {
  if (!network::is_connected() || body == nullptr || capacity == 0 || length == nullptr) return false;
  usp_network::HttpsTransaction network_tx(
      "region-temp", usp_network::HttpsPriority::BACKGROUND, 2500);
  if (!network_tx.acquired()) return false;
  HttpBodyCollector collector{body, capacity, 0, false};
  esp_http_client_config_t config{};
  config.url = url.c_str();
  config.method = HTTP_METHOD_GET;
  config.timeout_ms = 8000;
  config.user_agent = USER_AGENT;
  config.event_handler = collect_http_body;
  config.user_data = &collector;
  config.buffer_size = 1536;
#if CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
  config.crt_bundle_attach = esp_crt_bundle_attach;
#endif
  auto *client = esp_http_client_init(&config);
  if (client == nullptr) return false;
  esp_http_client_set_header(client, "Accept", "application/json");
  const esp_err_t error = esp_http_client_perform(client);
  const int status = esp_http_client_get_status_code(client);
  esp_http_client_cleanup(client);
  if (error != ESP_OK || status != 200 || collector.overflow) return false;
  *length = collector.size;
  return true;
}

bool RegionTemperatureClient::parse_response_(
    const char *body, size_t length, Snapshot *next) const {
  if (body == nullptr || next == nullptr || this->time_source_ == nullptr) return false;
  const auto now = this->time_source_->now();
  if (!now.is_valid() || now.timestamp <= 0) return false;
  auto document = json::parse_json(reinterpret_cast<const uint8_t *>(body), length);
  if (document.isNull()) return false;
  JsonObjectConst current = document["current"].as<JsonObjectConst>();
  JsonObjectConst units = document["current_units"].as<JsonObjectConst>();
  if (current.isNull() || units.isNull()) return false;
  const char *unit = units["temperature_2m"] | "";
  const char *time_unit = units["time"] | "";
  if (std::strcmp(unit, "°C") != 0 || std::strcmp(time_unit, "unixtime") != 0) return false;
  if (!document["utc_offset_seconds"].is<int32_t>() ||
      document["utc_offset_seconds"].as<int32_t>() != 0) return false;
  if (!current["time"].is<int64_t>() || !current["temperature_2m"].is<double>()) return false;
  const int64_t epoch = current["time"].as<int64_t>();
  const float temperature = current["temperature_2m"].as<float>();
  if (epoch <= 0 || epoch > UINT32_MAX || !temperature_valid(temperature)) return false;
  if (!sample_fresh(static_cast<uint32_t>(epoch), static_cast<uint32_t>(now.timestamp))) return false;
  next->valid = true;
  next->fetch_ok = true;
  next->stale = false;
  next->temperature_c = temperature;
  next->sample_epoch = static_cast<uint32_t>(epoch);
  return true;
}

bool RegionTemperatureClient::publish_(const Request &request, Snapshot next) {
  std::lock_guard<std::mutex> request_lock(this->request_mutex_);
  if (request.generation != this->request_generation_ ||
      request.region_id != this->selected_region_id_) return false;
  std::lock_guard<std::mutex> state_lock(this->state_mutex_);
  next.region_id = request.region_id;
  next.received_ms = millis();
  next.sequence = this->snapshot_.sequence + 1;
  this->snapshot_ = next;
  this->update_pending_.store(true, std::memory_order_release);
  return true;
}

void RegionTemperatureClient::mark_fetch_failed_(const Request &request) {
  std::lock_guard<std::mutex> request_lock(this->request_mutex_);
  if (request.generation != this->request_generation_ ||
      request.region_id != this->selected_region_id_) return;
  std::lock_guard<std::mutex> state_lock(this->state_mutex_);
  this->snapshot_.fetch_ok = false;
  this->update_pending_.store(true, std::memory_order_release);
}

std::string RegionTemperatureClient::build_url_(const ReferencePoint &point) const {
  char url[320];
  std::snprintf(
      url, sizeof(url),
      "https://api.open-meteo.com/v1/forecast?latitude=%.6f&longitude=%.6f&current=temperature_2m&timeformat=unixtime&timezone=GMT",
      point.latitude, point.longitude);
  return std::string(url);
}

bool RegionTemperatureClient::is_stale_(const Snapshot &snapshot) const {
  if (!snapshot.valid || snapshot.received_ms == 0) return true;
  return millis() - snapshot.received_ms > this->stale_after_ms_;
}

uint32_t RegionTemperatureClient::worker_free_stack_bytes_() const {
  if (this->worker_task_ == nullptr) return 0;
  return static_cast<uint32_t>(
      uxTaskGetStackHighWaterMark(this->worker_task_) * sizeof(StackType_t));
}

}  // namespace esphome::usp_region_temperature
