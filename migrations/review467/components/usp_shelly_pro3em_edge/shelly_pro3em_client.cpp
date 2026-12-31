#include "shelly_pro3em_client.h"
#include "pro3em_freshness.h"

#include "esphome/components/json/json_util.h"
#include "esphome/components/network/util.h"
#include "esphome/core/defines.h"
#include "esphome/core/log.h"

#include "esp_heap_caps.h"
#include "esp_http_client.h"
#ifdef USE_MDNS
#include "mdns.h"
#endif

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string_view>
#include <vector>
#include <utility>

namespace esphome::usp_shelly_pro3em_edge {

static const char *const TAG = "usp.shelly_em";
static constexpr size_t MAX_BODY_BYTES = 2048;
static constexpr char USER_AGENT[] =
    "UkraineStatusPanel/" ESPHOME_PROJECT_VERSION;

namespace {

struct BodyCapture {
  std::string body;
  bool overflow{false};
};

bool time_reached(uint32_t now, uint32_t target) {
  return static_cast<int32_t>(now - target) >= 0;
}

esp_err_t capture_body(esp_http_client_event_t *event) {
  auto *capture = static_cast<BodyCapture *>(event->user_data);
  if (capture == nullptr || event->event_id != HTTP_EVENT_ON_DATA) return ESP_OK;
  if (event->data_len <= 0) return ESP_OK;
  const size_t length = static_cast<size_t>(event->data_len);
  if (capture->body.size() + length > MAX_BODY_BYTES) {
    capture->overflow = true;
    return ESP_FAIL;
  }
  capture->body.append(static_cast<const char *>(event->data), length);
  return ESP_OK;
}

struct JsonKeyScope {
  char opening;
  std::vector<std::string_view> keys;
};

inline bool unique_json_keys(std::string_view body) {
  std::vector<JsonKeyScope> scopes;
  for (std::size_t index = 0; index < body.size();) {
    const char character = body[index];
    if (character == '{' || character == '[') {
      if (scopes.size() >= 16) return false;
      scopes.push_back({character, {}});
      ++index;
      continue;
    }
    if (character == '}' || character == ']') {
      if (scopes.empty() || scopes.back().opening !=
          (character == '}' ? '{' : '[')) return false;
      scopes.pop_back();
      ++index;
      continue;
    }
    if (character != '"') { ++index; continue; }
    const std::size_t start = ++index;
    bool escaped = false;
    for (; index < body.size(); ++index) {
      if (escaped) { escaped = false; continue; }
      if (body[index] == '\\') { escaped = true; continue; }
      if (body[index] == '"') break;
    }
    if (index == body.size()) return false;
    const auto name = body.substr(start, index++ - start);
    std::size_t next = index;
    while (next < body.size() &&
           (body[next] == ' ' || body[next] == '\t' ||
            body[next] == '\r' || body[next] == '\n')) ++next;
    if (next < body.size() && body[next] == ':') {
      if (scopes.empty() || scopes.back().opening != '{' ||
          name.find('\\') != std::string_view::npos) return false;
      auto &keys = scopes.back().keys;
      if (std::find(keys.begin(), keys.end(), name) != keys.end())
        return false;
      keys.push_back(name);
    }
  }
  return scopes.empty();
}

bool numeric(JsonVariantConst item, float *value, bool required) {
  if (item.isNull()) {
    *value = NAN;
    return !required;
  }
  if (!(item.is<int>() || item.is<float>() || item.is<double>())) return false;
  *value = item.as<float>();
  return std::isfinite(*value);
}

bool empty_errors(JsonVariantConst value) {
  if (value.isNull()) return true;
  if (!value.is<JsonArrayConst>()) return false;
  return value.as<JsonArrayConst>().size() == 0;
}

bool read_warnings(JsonVariantConst value, bool *warning) {
  *warning = false;
  if (value.isNull()) return true;
  if (!value.is<JsonArrayConst>()) return false;
  JsonArrayConst entries = value.as<JsonArrayConst>();
  for (JsonVariantConst entry : entries) {
    if (!entry.is<const char *>()) return false;
    const char *name = entry.as<const char *>();
    if (name == nullptr || *name == '\0') return false;
  }
  *warning = entries.size() != 0;
  return true;
}

bool verified_identity(const std::string &body) {
  if (body.empty() || body.size() > 2048 ||
      !unique_json_keys(body)) return false;
  auto document = json::parse_json(body);
  if (document.isNull() || !document.is<JsonObject>()) return false;
  JsonObjectConst root = document.as<JsonObjectConst>();
  if (!root["model"].is<const char *>()) return false;
  const auto model = root["model"].as<JsonString>();
  return !model.isNull() &&
         std::string_view(model.c_str(), model.size()) == "SPEM-003CEBEU63"
         && root["gen"].is<int>() && root["gen"].as<int>() == 2;
}

/** The meter's own name from its checked answer; empty when unusual. */
std::string meter_name_from(const std::string &body) {
  auto document = json::parse_json(body);
  if (document.isNull() || !document.is<JsonObject>()) return "";
  const JsonObjectConst root = document.as<JsonObjectConst>();
  if (!root["id"].is<const char *>()) return "";
  const std::string name = root["id"].as<const char *>();
  return meter_name_valid(name) ? name : "";
}

/** Ask the home network which address belongs to this name. */
std::string address_of([[maybe_unused]] const std::string &name) {
#ifdef USE_MDNS
  static constexpr uint32_t WAIT_MS = 2000;
  esp_ip4_addr_t address{};
  if (mdns_query_a(name.c_str(), WAIT_MS, &address) != ESP_OK) return "";
  char text[16];
  std::snprintf(text, sizeof(text), IPSTR, IP2STR(&address));
  return text;
#else
  return "";
#endif
}

/**
 * Read how long the meter has been running and why it started.
 * Shelly does not document the reasons. The chip inside calls 1 "power was
 * switched on", and this meter answered 1 after the real power cut of
 * 24.12.2026. Any other number is not taken for a power cut.
 */
bool parse_start(const std::string &body, bool *by_power, uint32_t *seconds) {
  static constexpr int POWER_ON = 1;
  if (body.empty() || body.size() > 2048 ||
      !unique_json_keys(body)) return false;
  auto document = json::parse_json(body);
  if (document.isNull() || !document.is<JsonObject>()) return false;
  JsonObjectConst root = document.as<JsonObjectConst>();
  if (!root["uptime"].is<uint32_t>() || !root["reset_reason"].is<int>())
    return false;
  *seconds = root["uptime"].as<uint32_t>();
  *by_power = root["reset_reason"].as<int>() == POWER_ON;
  return true;
}

/**
 * Accept device-wide errors only when the readings are still usable.
 *
 * A lost phase breaks the phase order, so "phase_sequence" is a warning. Any
 * other error, such as a missing sensor type, makes all numbers unreliable.
 */
bool usable_device_errors(JsonVariantConst value, bool *warning) {
  if (!read_warnings(value, warning)) return false;
  for (JsonVariantConst entry : value.as<JsonArrayConst>()) {
    const auto name = entry.as<JsonString>();
    if (name.isNull() ||
        std::string_view(name.c_str(), name.size()) != "phase_sequence")
      return false;
  }
  return true;
}

/** A phase without voltage has no frequency, and that is a valid reading. */
bool plausible_frequency(EmPhase *phase) {
  static constexpr float DEAD_PHASE_VOLTS = 50.0f;
  if (phase->freq >= 40 && phase->freq <= 70) return true;
  phase->freq = NAN;
  return phase->voltage < DEAD_PHASE_VOLTS;
}

/** Read one phase; on failure keep only the reason, never a partial reading. */
bool parse_phase(JsonObjectConst root, char prefix, EmPhase *out) {
  const std::string id(1, prefix);
  const auto field = [&](const char *suffix) { return id + suffix; };
  EmPhase next{};
  if (!empty_errors(root[field("_errors").c_str()])) {
    out->meter_error = true;
    return false;
  }
  if (!read_warnings(root[field("_flags").c_str()], &next.warning))
    return false;
  if (!numeric(root[field("_voltage").c_str()], &next.voltage, true) ||
      !numeric(root[field("_freq").c_str()], &next.freq, false) ||
      !numeric(root[field("_current").c_str()], &next.current, true) ||
      !numeric(root[field("_act_power").c_str()], &next.act_power, true))
    return false;
  if (!numeric(root[field("_aprt_power").c_str()], &next.aprt_power, false) ||
      !numeric(root[field("_pf").c_str()], &next.pf, false))
    return false;
  if (next.voltage < 0 || next.voltage > 300 || next.current < 0 ||
      !plausible_frequency(&next))
    return false;
  next.valid = true;
  *out = next;
  return true;
}

/** Read all phases; one unreadable phase does not discard the others. */
bool parse_three_phase(const std::string &body,
                       std::array<EmPhase, 3> *channels) {
  if (body.empty() || body.size() > 2048 ||
      !unique_json_keys(body)) return false;
  auto document = json::parse_json(body);
  if (document.isNull() || !document.is<JsonObject>()) return false;
  JsonObjectConst root = document.as<JsonObjectConst>();
  bool order_warning = false;
  if (!root["id"].is<int>() || root["id"].as<int>() != 0 ||
      !usable_device_errors(root["errors"], &order_warning)) return false;
  std::array<EmPhase, 3> next{};
  bool any_valid = false;
  for (unsigned index = 0; index < next.size(); ++index) {
    if (!parse_phase(root, "abc"[index], &next[index])) continue;
    next[index].warning |= order_warning;
    any_valid = true;
  }
  if (!any_valid) return false;
  *channels = next;
  return true;
}

}  // namespace

void ShellyPro3EmClient::setup() {
  this->next_refresh_ms_ = millis() + this->initial_delay_ms_;
  const BaseType_t result = xTaskCreatePinnedToCoreWithCaps(
      worker_entry, "usp_shelly", 8192, this, 1, &this->worker_task_, 0,
      MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (result == pdPASS) {
    ESP_LOGI(TAG, "Worker started");
    return;
  }
  this->worker_task_ = nullptr;
  this->mark_failed();
  ESP_LOGE(TAG, "Worker could not start");
}

void ShellyPro3EmClient::loop() {
  const bool pending = this->update_pending_.exchange(false);
  const bool fresh = this->ui_sample_fresh();
  const bool previous = this->last_ui_fresh_.exchange(fresh);
  if (should_notify_ui(pending, previous, fresh))
    this->update_trigger_.trigger();
}

void ShellyPro3EmClient::dump_config() {
  ESP_LOGCONFIG(TAG, "Shelly Pro 3EM 3CT63 Monitor");
  ESP_LOGCONFIG(TAG, "  Enabled: %s", YESNO(this->enabled()));
  ESP_LOGCONFIG(TAG, "  Endpoint: %s:%u", this->host().c_str(),
                static_cast<unsigned>(this->port()));
  ESP_LOGCONFIG(TAG, "  Refresh: %lu ms",
                static_cast<unsigned long>(this->refresh_interval_ms_));
  ESP_LOGCONFIG(TAG, "  Timeout: %lu ms",
                static_cast<unsigned long>(this->connect_timeout_ms_));
}

// All configuration changes use config_mutex_ before state_mutex_.
void ShellyPro3EmClient::invalidate_locked_() {
  ++this->config_generation_;
  {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    this->snapshot_ = Snapshot{};
  }
  this->refresh_requested_.store(true, std::memory_order_release);
  this->update_pending_.store(true, std::memory_order_release);
}

void ShellyPro3EmClient::set_enabled(bool value) {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  if (this->enabled_.load() == value) return;
  this->enabled_.store(value, std::memory_order_release);
  this->invalidate_locked_();
}

void ShellyPro3EmClient::set_host(const std::string &value) {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  if (this->host_ == value) return;
  this->host_ = value;
  this->invalidate_locked_();
}

void ShellyPro3EmClient::set_port(uint16_t value) {
  const uint16_t port = value == 0 ? 80 : value;
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  if (this->port_.load() == port) return;
  this->port_.store(port, std::memory_order_release);
  this->invalidate_locked_();
}

void ShellyPro3EmClient::set_password(const std::string &value) {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  if (this->password_ == value) return;
  this->password_ = value;
  this->invalidate_locked_();
}

/** Copy one endpoint for both channels and reject old replies at publication. */
ShellyPro3EmClient::Request ShellyPro3EmClient::request_copy_() const {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  return {this->host_, this->password_, this->port_.load(),
          this->config_generation_, this->enabled_.load()};
}

/** Return all display fields from the same completed refresh. */
ShellyPro3EmClient::Snapshot ShellyPro3EmClient::snapshot() const {
  Snapshot result{};
  {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    result = this->snapshot_;
  }
  if (result.complete)
    result.reason = usp_shelly_status465::current(
        result.reason, result.last_success_ms, millis_64(), network::is_connected());
  if (result.complete && result.reason != usp_shelly_status465::Reason::Ready) {
    result.complete = false;
    result.reachable = false;
    result.model_verified = false;
    result.channels = {};
  }
  return result;
}

/** Read only the health fields required by loop(), under the same lock. */
bool ShellyPro3EmClient::ui_sample_fresh() const {
  bool complete;
  uint64_t seen;
  usp_shelly_status465::Reason reason;
  {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    complete = this->snapshot_.complete;
    seen = this->snapshot_.last_success_ms;
    reason = this->snapshot_.reason;
  }
  return complete && usp_shelly_status465::current(
      reason, seen, millis_64(), network::is_connected()) ==
      usp_shelly_status465::Reason::Ready;
}

void ShellyPro3EmClient::set_meter_name(const std::string &value) {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  this->meter_name_ = meter_name_valid(value) ? value : "";
}

std::string ShellyPro3EmClient::meter_name() const {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  return this->meter_name_;
}

std::string ShellyPro3EmClient::take_found_host() {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  return std::exchange(this->found_host_, std::string{});
}

void ShellyPro3EmClient::request_refresh() {
  if (this->enabled() && this->configured()) this->refresh_requested_.store(true);
}

bool ShellyPro3EmClient::configured() const {
  return !this->host_copy_().empty() && this->port() != 0;
}

bool ShellyPro3EmClient::reachable() const {
  return this->snapshot().reachable;
}

bool ShellyPro3EmClient::complete() const {
  return this->snapshot().complete;
}

bool ShellyPro3EmClient::auth_required() const {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  return this->snapshot_.auth_required;
}

EmPhase ShellyPro3EmClient::channel(uint8_t index) const {
  const auto state = this->snapshot();
  return index < state.channels.size()
             ? state.channels[index] : EmPhase{};
}

int ShellyPro3EmClient::last_code() const {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  return this->snapshot_.last_code;
}

uint32_t ShellyPro3EmClient::last_duration_ms() const {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  return this->snapshot_.duration_ms;
}

uint32_t ShellyPro3EmClient::error_count() const {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  return this->snapshot_.errors;
}

uint32_t ShellyPro3EmClient::sequence() const {
  std::lock_guard<std::mutex> lock(this->state_mutex_);
  return this->snapshot_.sequence;
}

std::string ShellyPro3EmClient::host() const { return this->host_copy_(); }

void ShellyPro3EmClient::worker_entry(void *argument) {
  auto *client = static_cast<ShellyPro3EmClient *>(argument);
  client->worker_loop();
  client->worker_task_ = nullptr;
  vTaskDelete(nullptr);
}

void ShellyPro3EmClient::worker_loop() {
  while (!this->stop_worker_.load(std::memory_order_acquire)) {
    const uint32_t now = millis();
    const bool manual = this->refresh_requested_.exchange(false);
    const bool due = time_reached(now, this->next_refresh_ms_);
    if ((manual || due) && this->enabled() && this->configured()) {
      this->perform_refresh_(!manual);
      this->next_refresh_ms_ = millis() + this->refresh_interval_ms_;
    } else if (due) {
      this->next_refresh_ms_ = now + this->refresh_interval_ms_;
    }
    vTaskDelay(pdMS_TO_TICKS(250));
  }
}

void ShellyPro3EmClient::perform_refresh_(bool scheduled) {
  const Request request = this->request_copy_();
  if (!request.enabled || request.host.empty()) return;
  Snapshot next{};
  const uint32_t started = millis();
  std::string body;
  bool auth = false;
  int code = 0;
  uint32_t rpc_ms = 0;
  const bool online = network::is_connected();
  if (online) {
    const bool info = this->fetch_rpc_(
        request, "Shelly.GetDeviceInfo", &body, &code, &rpc_ms, &auth);
    next.model_verified = info && verified_identity(body);
    if (next.model_verified) {
      const std::string name = meter_name_from(body);
      if (!name.empty()) this->set_meter_name(name);
      this->read_start_(request, &next);
      body.clear();
      const bool sample = this->fetch_rpc_(
          request, "EM.GetStatus?id=0", &body, &code, &rpc_ms, &auth);
      next.complete = sample && parse_three_phase(body, &next.channels);
    }
  }
  next.reason = next.complete ? usp_shelly_status465::Reason::Ready
                              : usp_shelly_status465::failure(online, code, next.model_verified);
  next.last_code = code;
  next.auth_required = auth;
  next.reachable = code > 0;
  next.duration_ms = millis() - started;
  next.errors = next.complete ? 0 : this->error_count() + 1;
  next.sequence = this->sequence() + 1;
  this->commit_(next, request.generation);
  ESP_LOGI(TAG, "Pro3EM identity=%s complete=%s code=%d duration=%lu ms",
           YESNO(next.model_verified), YESNO(next.complete), code,
           static_cast<unsigned long>(next.duration_ms));
  if (this->finder_.due(online, next.reachable, millis()))
    this->find_meter_(request);
}

/**
 * The router may have given the meter another address. Offer the new one only
 * after the same meter has answered there. The password is not sent for this.
 */
void ShellyPro3EmClient::find_meter_(const Request &request) {
  const std::string name = this->meter_name();
  if (name.empty()) return;
  Request found = request;
  found.password.clear();
  found.host = address_of(name);
  if (found.host.empty() || found.host == request.host) return;
  std::string body;
  int code = 0;
  uint32_t duration = 0;
  bool auth = false;
  if (!this->fetch_rpc_(found, "Shelly.GetDeviceInfo", &body, &code, &duration, &auth) ||
      !verified_identity(body) || meter_name_from(body) != name) return;
  ESP_LOGI(TAG, "Pro3EM answers at a new address");
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  if (request.generation != this->config_generation_) return;
  this->found_host_ = found.host;
  this->update_pending_.store(true, std::memory_order_release);
}

/**
 * After a silence ask the meter when it started. While it keeps answering it
 * cannot have restarted, so the earlier answer is reused.
 */
void ShellyPro3EmClient::read_start_(const Request &request, Snapshot *next) {
  const Snapshot previous = this->snapshot();
  // A question without an answer is asked again with the next reading.
  if (previous.complete && previous.started_ms != 0) {
    next->started_by_power = previous.started_by_power;
    next->started_ms = previous.started_ms;
    return;
  }
  std::string body;
  int code = 0;
  uint32_t duration = 0, seconds = 0;
  bool auth = false, by_power = false;
  if (!this->fetch_rpc_(request, "Sys.GetStatus", &body, &code, &duration, &auth) ||
      !parse_start(body, &by_power, &seconds)) return;
  next->started_by_power = by_power;
  next->started_ms = static_cast<int64_t>(millis_64()) - int64_t{seconds} * 1000;
  ESP_LOGI(TAG, "Pro3EM running for %lu s, started by power=%s",
           static_cast<unsigned long>(seconds), YESNO(by_power));
}

bool ShellyPro3EmClient::fetch_rpc_(const Request &request,
                                   const char *method, std::string *body,
                                   int *code, uint32_t *duration_ms,
                                   bool *auth_required) {
  // Each request reports its own result, including early connection failures.
  *code = 0;
  *auth_required = false;
  if (std::strcmp(method, "Shelly.GetDeviceInfo") != 0 &&
      std::strcmp(method, "Sys.GetStatus") != 0 &&
      std::strcmp(method, "EM.GetStatus?id=0") != 0) return false;
  const std::string url = "http://" + request.host + ":" +
      std::to_string(request.port) + "/rpc/" + method;
  BodyCapture capture;
  esp_http_client_config_t config = {};
  config.url = url.c_str();
  config.method = HTTP_METHOD_GET;
  config.disable_auto_redirect = true;
  config.timeout_ms = static_cast<int>(this->connect_timeout_ms_);
  config.user_agent = USER_AGENT;
  config.event_handler = capture_body;
  config.user_data = &capture;
  config.buffer_size = 1024;
  config.buffer_size_tx = 256;
  if (!request.password.empty()) {
    config.username = "admin";
    config.password = request.password.c_str();
    config.auth_type = HTTP_AUTH_TYPE_DIGEST;
  }
  esp_http_client_handle_t client = esp_http_client_init(&config);
  if (client == nullptr) return false;
  const uint32_t started = millis();
  const esp_err_t error = esp_http_client_perform(client);
  *duration_ms = millis() - started;
  *code = esp_http_client_get_status_code(client);
  esp_http_client_cleanup(client);
  *auth_required = *code == 401;
  if (error != ESP_OK || *code != 200 || capture.overflow) return false;
  *body = std::move(capture.body);
  return true;
}

std::string ShellyPro3EmClient::host_copy_() const {
  std::lock_guard<std::mutex> lock(this->config_mutex_);
  return this->host_;
}

void ShellyPro3EmClient::commit_(const Snapshot &next, uint64_t generation) {
  std::lock_guard<std::mutex> config_lock(this->config_mutex_);
  if (generation != this->config_generation_) return;
  {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    const uint64_t observed = usp_shelly_status465::last_success(
        next.complete, this->snapshot_.last_success_ms, millis_64());
    this->snapshot_ = next;
    this->snapshot_.last_success_ms = observed;
  }
  this->update_pending_.store(true, std::memory_order_release);
}

}  // namespace esphome::usp_shelly_pro3em_edge
