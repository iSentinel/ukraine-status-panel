#include "ai_direct_client.h"
#include "ai_parse.h"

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

#include <algorithm>

namespace esphome::usp_ai_direct {

static const char *const TAG = "usp.ai";
static constexpr char USER_AGENT[] =
    "UkraineStatusPanel/" ESPHOME_PROJECT_VERSION;
static constexpr size_t MAX_BODY = 4096;
static constexpr const char *const NAMES[PROVIDERS] = {"OpenRouter", "DeepSeek"};
static constexpr const char *const URLS[PROVIDERS] = {
    "https://openrouter.ai/api/v1/key",
    "https://api.deepseek.com/user/balance"};

namespace {

// Collect the answer, but stop when it is larger than expected.
esp_err_t collect_body(esp_http_client_event_t *event) {
  if (event->event_id != HTTP_EVENT_ON_DATA || event->data_len <= 0)
    return ESP_OK;
  auto *body = static_cast<std::string *>(event->user_data);
  if (body->size() + event->data_len > MAX_BODY) return ESP_FAIL;
  body->append(static_cast<const char *>(event->data), event->data_len);
  return ESP_OK;
}

esp_http_client_config_t request_config(const char *url, std::string *body) {
  esp_http_client_config_t config = {};
  config.url = url;
  config.method = HTTP_METHOD_GET;
  config.timeout_ms = 8000;
  config.user_agent = USER_AGENT;
  config.event_handler = collect_body;
  config.user_data = body;
  config.buffer_size = 1024;
  config.buffer_size_tx = 1024;
  // The key must never follow a redirect to another address.
  config.disable_auto_redirect = true;
#if CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
  config.crt_bundle_attach = esp_crt_bundle_attach;
#endif
  return config;
}

}  // namespace

void AiDirectClient::setup() {
  // The stack lives in PSRAM; 10240 bytes is what a TLS connection needs
  // (6144 overflowed on this panel in the fuel client).
  const BaseType_t result = xTaskCreatePinnedToCoreWithCaps(
      worker_entry, "usp_ai", 10240, this, 1, &this->worker_task_, 0,
      MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (result == pdPASS) return;
  this->worker_task_ = nullptr;
  this->mark_failed();
  ESP_LOGE(TAG, "AI limits worker could not start");
}

void AiDirectClient::loop() {
  if (this->update_pending_.exchange(false)) this->update_trigger_.trigger();
}

void AiDirectClient::dump_config() {
  ESP_LOGCONFIG(TAG, "AI limits (direct)");
  for (int index = 0; index < PROVIDERS; ++index) {
    const auto status = this->snapshot(static_cast<Provider>(index)).status;
    ESP_LOGCONFIG(TAG, "  %s key: %s", NAMES[index],
                  YESNO(status != Status::NO_KEY));
  }
}

void AiDirectClient::set_key(Provider provider, const std::string &key) {
  {
    std::lock_guard<std::mutex> lock(this->mutex_);
    Slot &slot = this->slots_[static_cast<int>(provider)];
    if (slot.key == key) return;
    slot.key = key;
    ++slot.generation;
    slot.snapshot = Snapshot{};
    if (!key.empty())
      slot.snapshot.status = usable_key(key) ? Status::WAITING : Status::BAD_KEY;
    // Right after start-up alerts and weather load first.
    slot.next_ms = std::max<uint64_t>(millis_64() + 1000, this->initial_delay_ms_);
  }
  this->update_pending_.store(true);
}

Snapshot AiDirectClient::snapshot(Provider provider) const {
  std::lock_guard<std::mutex> lock(this->mutex_);
  return this->slots_[static_cast<int>(provider)].snapshot;
}

void AiDirectClient::worker_entry(void *argument) {
  auto *client = static_cast<AiDirectClient *>(argument);
  while (true) {
    for (int index = 0; index < PROVIDERS; ++index)
      client->refresh_(static_cast<Provider>(index), millis_64());
    vTaskDelay(pdMS_TO_TICKS(1000));
  }
}

void AiDirectClient::refresh_(Provider provider, uint64_t now) {
  std::string key;
  uint32_t generation;
  {
    std::lock_guard<std::mutex> lock(this->mutex_);
    const Slot &slot = this->slots_[static_cast<int>(provider)];
    // A refused key is not sent again until the owner changes it.
    if (slot.key.empty() || slot.snapshot.status == Status::BAD_KEY ||
        now < slot.next_ms)
      return;
    key = slot.key;
    generation = slot.generation;
  }
  this->finish_(provider, generation, this->request_(provider, key));
}

AiDirectClient::Answer AiDirectClient::request_(Provider provider,
                                                const std::string &key) {
  Answer answer;
  if (!network::is_connected()) return answer;
  usp_network::HttpsTransaction gate(
      "ai.limits", usp_network::HttpsPriority::BACKGROUND, 8000);
  answer.gate_busy = !gate.acquired();
  if (answer.gate_busy) return answer;
  const auto config = request_config(URLS[static_cast<int>(provider)], &answer.body);
  esp_http_client_handle_t client = esp_http_client_init(&config);
  if (client == nullptr) return answer;
  esp_http_client_set_header(client, "Authorization", ("Bearer " + key).c_str());
  esp_http_client_set_header(client, "Accept", "application/json");
  const esp_err_t error = esp_http_client_perform(client);
  if (error == ESP_OK) answer.status = esp_http_client_get_status_code(client);
  esp_http_client_cleanup(client);
  ESP_LOGI(TAG, "%s status=%d err=%s bytes=%u",
           NAMES[static_cast<int>(provider)], answer.status,
           esp_err_to_name(error), static_cast<unsigned>(answer.body.size()));
  return answer;
}

void AiDirectClient::finish_(Provider provider, uint32_t generation,
                             const Answer &answer) {
  Snapshot fresh;
  const bool ok = answer.status == 200 &&
                  parse_answer(provider, answer.body, &fresh);
  std::lock_guard<std::mutex> lock(this->mutex_);
  Slot &slot = this->slots_[static_cast<int>(provider)];
  if (slot.generation != generation) return;  // The key changed meanwhile.
  const uint64_t now = millis_64();
  slot.next_ms = now + (answer.gate_busy ? GATE_BUSY_RETRY_MS
                        : ok             ? this->refresh_interval_ms_
                                         : RETRY_MS);
  if (answer.gate_busy) return;
  if (ok) {
    slot.snapshot = fresh;
    slot.snapshot.status = Status::READY;
    slot.snapshot.has_data = true;
    slot.snapshot.received_ms = now;
  } else if (answer.status == 401 || answer.status == 403) {
    slot.snapshot = Snapshot{};
    slot.snapshot.status = Status::BAD_KEY;
  } else {
    slot.snapshot.status = Status::FAILED;
  }
  this->update_pending_.store(true);
}

}  // namespace esphome::usp_ai_direct
