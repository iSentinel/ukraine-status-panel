#include "official_alerts_client.h"

#include "answer_age.h"
#include "gzip_frame.h"
#include "neptun_freshness_policy.h"
#include "siren_alert_reader.h"
#include "usp_http_retry_after.h"

#include "esphome/components/json/json_util.h"
#include "esphome/components/usp_weather/network_gate.h"
#include "esphome/core/defines.h"
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"

#include "esp_crt_bundle.h"
#include "esp_rom_crc.h"
#include "miniz.h"

#include <cstdlib>
#include <cstring>

namespace esphome::usp_neptun {

static const char *const TAG = "usp.official";
// The list of all regions is asked for with compression (gzip), see
// https://github.com/PaulAnnekov/uasiren/issues/25, once per cycle (20 s).
static constexpr char REGIONS_URL[] = "https://siren.pp.ua/api/v3/alerts";
static constexpr char KYIV_URL[] =
    "https://kyiv.digital/open-api/air-alert/state";
static constexpr char USER_AGENT[] =
    "UkraineStatusPanel/" ESPHOME_PROJECT_VERSION;
static constexpr size_t MAX_BODY = 65536;
static constexpr uint32_t MAX_TEXT = 524288;
static constexpr uint32_t GATE_WAIT_MS = 12000;
// A copy that the service itself calls older than this is not used.
static constexpr int MAX_SNAPSHOT_AGE_S = 60;
// The one-day rule for communities needs a fresh look now and then.
static constexpr uint32_t FULL_LIST_MS = 600000;

namespace {

/// Memory in PSRAM that frees itself. `data` is null when there is no room.
template<typename T> struct PsramBlock {
  explicit PsramBlock(size_t count) : count(count) {
    this->data = RAMAllocator<T>(RAMAllocator<T>::ALLOC_EXTERNAL).allocate(count);
  }
  ~PsramBlock() {
    if (this->data != nullptr) RAMAllocator<T>().deallocate(this->data, this->count);
  }
  PsramBlock(const PsramBlock &) = delete;
  PsramBlock &operator=(const PsramBlock &) = delete;
  T *data;
  size_t count;
};

/// What one answer brought.
struct Answer {
  explicit Answer(size_t capacity) : body(capacity) {}
  PsramBlock<uint8_t> body;
  size_t size{0};
  bool gzip{false};
  int age_s{0};     // age of the list, as siren.pp.ua reports it
  AnswerAge age{};  // age of the copy, from the usual headers
  std::string etag;

  bool add(const void *data, size_t length) {
    if (this->body.data == nullptr || length > this->body.count - this->size)
      return false;
    std::memcpy(this->body.data + this->size, data, length);
    this->size += length;
    return true;
  }
  void header(const char *key, const char *value) {
    using usp_http_retry_after::ascii_iequal;
    if (ascii_iequal(key, "Content-Encoding")) this->gzip = ascii_iequal(value, "gzip");
    if (ascii_iequal(key, "X-Snapshot-Age")) this->age_s = std::atoi(value);
    this->age.header(key, value);
    if (ascii_iequal(key, "ETag")) this->etag = value;
  }
};

esp_err_t on_event(esp_http_client_event_t *event) {
  auto *answer = static_cast<Answer *>(event->user_data);
  if (answer == nullptr) return ESP_OK;
  if (event->event_id == HTTP_EVENT_ON_HEADER)
    answer->header(event->header_key, event->header_value);
  if (event->event_id != HTTP_EVENT_ON_DATA || event->data_len <= 0) return ESP_OK;
  return answer->add(event->data, event->data_len) ? ESP_OK : ESP_FAIL;
}

/// Send the request and collect the answer. Returns the HTTP code, 0 on error.
int perform(esp_http_client_handle_t client, Answer *answer) {
  esp_http_client_set_user_data(client, answer);
  const uint32_t started = millis();
  const esp_err_t error = esp_http_client_perform(client);
  const int status = esp_http_client_get_status_code(client);
  const bool complete = status == 304 || esp_http_client_is_complete_data_received(client);
  esp_http_client_set_user_data(client, nullptr);
  esp_http_client_close(client);
  ESP_LOGD(TAG, "Request ended err=%s status=%d bytes=%u ms=%lu",
           esp_err_to_name(error), status, static_cast<unsigned>(answer->size),
           static_cast<unsigned long>(millis() - started));
  return error == ESP_OK && complete ? status : 0;
}

/// Unpack a gzip answer into `text`, which has room for frame.size bytes.
bool unpack(const GzipFrame &frame, uint8_t *text) {
  PsramBlock<tinfl_decompressor> state(1);
  if (state.data == nullptr) return false;
  tinfl_init(state.data);
  size_t read = frame.packed_size, written = frame.size;
  const tinfl_status status = tinfl_decompress(
      state.data, frame.packed, &read, text, text, &written,
      TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
  return status == TINFL_STATUS_DONE && written == frame.size &&
         esp_rom_crc32_le(0, text, frame.size) == frame.crc;
}

bool parse_regions(const uint8_t *text, size_t size, AlertScanResult *result) {
  json::SpiRamAllocator allocator;
  JsonDocument doc(&allocator);
  const auto error = deserializeJson(doc, text, size,
                                     DeserializationOption::Filter(siren_filter()));
  return !error && read_siren_alerts(doc, threat_now_epoch(), result);
}

}  // namespace

bool OfficialAlertsClient::open_(esp_http_client_handle_t *client, const char *url) {
  if (*client != nullptr) return true;
  esp_http_client_config_t config = {};
  config.url = url;
  config.method = HTTP_METHOD_GET;
  config.timeout_ms = 7000;
  config.user_agent = USER_AGENT;
  config.event_handler = on_event;
  config.buffer_size = 1024;
  config.buffer_size_tx = 512;
#if CONFIG_ESP_TLS_CLIENT_SESSION_TICKETS
  config.save_client_session = true;
#endif
  config.crt_bundle_attach = esp_crt_bundle_attach;
  *client = esp_http_client_init(&config);
  if (*client == nullptr) return false;
  esp_http_client_set_header(*client, "Accept", "application/json");
  return true;
}

void OfficialAlertsClient::close() {
  for (auto *client : {&this->regions_client_, &this->kyiv_client_}) {
    if (*client != nullptr) esp_http_client_cleanup(*client);
    *client = nullptr;
  }
}

bool OfficialAlertsClient::read_regions_(const uint8_t *data, size_t size,
                                         bool gzip, AlertScanResult *result) {
  if (!gzip) return parse_regions(data, size, result);
  const GzipFrame frame = gzip_frame(data, size);
  if (!frame.valid || frame.size == 0 || frame.size > MAX_TEXT) return false;
  PsramBlock<uint8_t> text(frame.size);
  if (text.data == nullptr || !unpack(frame, text.data)) return false;
  return parse_regions(text.data, frame.size, result);
}

FetchEnd OfficialAlertsClient::fetch_regions(AlertScanResult *result) {
  usp_network::HttpsTransaction gate(
      "siren.alerts", usp_network::HttpsPriority::CRITICAL, GATE_WAIT_MS);
  if (!gate.acquired()) return FetchEnd::BUSY;
  if (!this->open_(&this->regions_client_, REGIONS_URL)) return FetchEnd::FAILED;
  if (millis() - this->last_full_ms_ >= FULL_LIST_MS) this->etag_.clear();
  esp_http_client_set_header(this->regions_client_, "Accept-Encoding", "gzip");
  if (this->etag_.empty())
    esp_http_client_delete_header(this->regions_client_, "If-None-Match");
  else
    esp_http_client_set_header(this->regions_client_, "If-None-Match",
                               this->etag_.c_str());

  Answer answer(MAX_BODY);
  const int status = perform(this->regions_client_, &answer);
  const bool unchanged = status == 304 && !this->etag_.empty();
  const bool usable = (status == 200 || unchanged) &&
                      answer.age_s <= MAX_SNAPSHOT_AGE_S;
  if (usable && !unchanged) {
    AlertScanResult next;
    if (this->read_regions_(answer.body.data, answer.size, answer.gzip, &next)) {
      next.bytes = answer.size;
      this->last_ = next;
      this->etag_ = answer.etag;
      this->last_full_ms_ = millis();
      *result = next;
      return FetchEnd::OK;
    }
  }
  if (usable && unchanged) {
    *result = this->last_;
    return FetchEnd::OK;
  }
  this->etag_.clear();
  ESP_LOGW(TAG, "siren.pp.ua: no usable list, status=%d bytes=%u age=%d", status,
           static_cast<unsigned>(answer.size), answer.age_s);
  return FetchEnd::FAILED;
}

FetchEnd OfficialAlertsClient::fetch_kyiv(int *level) {
  usp_network::HttpsTransaction gate(
      "kyiv.alert", usp_network::HttpsPriority::CRITICAL, GATE_WAIT_MS);
  if (!gate.acquired()) return FetchEnd::BUSY;
  if (!this->open_(&this->kyiv_client_, KYIV_URL)) return FetchEnd::FAILED;
  Answer answer(4096);
  const int status = perform(this->kyiv_client_, &answer);
  JsonDocument doc;
  // An old "no alert" from a cache must not count as an answer.
  const int age = answer.age.seconds(threat_now_epoch());
  const bool parsed = status == 200 && fresh_answer(age, MAX_SNAPSHOT_AGE_S) &&
      !deserializeJson(doc, answer.body.data, answer.size);
  const int found = parsed ? read_kyiv_level(doc) : KyivCity::NO_ANSWER;
  if (found == KyivCity::NO_ANSWER) {
    ESP_LOGW(TAG, "Kyiv Digital: no usable answer, status=%d age=%d", status, age);
    return FetchEnd::FAILED;
  }
  *level = found;
  return FetchEnd::OK;
}

}  // namespace esphome::usp_neptun
