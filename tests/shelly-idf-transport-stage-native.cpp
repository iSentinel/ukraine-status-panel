#include "shelly_idf_transport_stage.h"

#include <cassert>
#include <algorithm>
#include <iostream>
#include <string>

using namespace usp_shelly_stage;

struct test_http_client {
  esp_http_client_config_t config;
  std::string url;
};

static int init_calls = 0;
static int cleanup_calls = 0;
static int http_status = 200;
static bool failed = false;
static bool init_failed = false;
static bool digest_seen = false;
static std::string response = R"({"id":0,"voltage":214.2})";
static uint32_t clock_value = 1234;

uint32_t fake_clock() { return clock_value; }

esp_http_client_handle_t esp_http_client_init(
    const esp_http_client_config_t *config) {
  ++init_calls;
  if (init_failed) return nullptr;
  assert(config->method == HTTP_METHOD_GET);
  assert(config->disable_auto_redirect);
  assert(config->timeout_ms == 1800);
  digest_seen = config->auth_type == HTTP_AUTH_TYPE_DIGEST &&
                config->username && config->password;
  return new test_http_client{*config, config->url};
}

esp_err_t esp_http_client_perform(esp_http_client_handle_t client) {
  if (failed) return ESP_FAIL;
  std::string body = response;
  if (client->url.find("/rpc/Shelly.GetDeviceInfo") != std::string::npos) {
    body = R"({"gen":2,"model":"SPEM-002CEBEU50","id":"shellyproem50-001122334455","mac":"001122334455"})";
  }
  for (size_t index = 0; index < body.size(); index += 100) {
    const size_t size = std::min(size_t(100), body.size() - index);
    esp_http_client_event_t event{
        HTTP_EVENT_ON_DATA, client->config.user_data,
        body.data() + index, static_cast<int>(size)};
    if (client->config.event_handler(&event) != ESP_OK) return ESP_FAIL;
  }
  return ESP_OK;
}

int esp_http_client_get_status_code(esp_http_client_handle_t) {
  return http_status;
}

esp_err_t esp_http_client_cleanup(esp_http_client_handle_t client) {
  ++cleanup_calls;
  delete client;
  return ESP_OK;
}

void verify_get_and_bounds() {
  IdfReadOnlyTransport transport(fake_clock);
  const auto good = transport.get("192.0.2.178", 80,
                                  "/rpc/EM1.GetStatus?id=0");
  assert(good.connected && good.status == 200);
  assert(good.received_ms == clock_value && good.body == response);
  assert(init_calls == 1 && cleanup_calls == 1);
  assert(!transport.get("shelly.lan", 80, "/rpc/Shelly.SetProfile").connected);
  assert(init_calls == 1);
  response = std::string(2200, 'x');
  const auto large = transport.get("shelly.lan", 80, "/rpc/EM.GetStatus?id=0");
  assert(large.overflow && !large.connected);
  assert(cleanup_calls == 2);
}

void verify_failure_and_digest() {
  IdfReadOnlyTransport transport(fake_clock, "test-private-placeholder");
  response = R"({"id":0,"voltage":214.2})";
  http_status = 401;
  auto value = transport.get("shelly.lan", 80, "/rpc/EM1.GetStatus?id=1");
  assert(value.connected && value.status == 401 && digest_seen);
  failed = true;
  value = transport.get("shelly.lan", 80, "/rpc/EM1.GetStatus?id=0");
  assert(!value.connected);
  failed = false;
  init_failed = true;
  value = transport.get("shelly.lan", 80, "/rpc/EM1.GetStatus?id=0");
  assert(!value.connected);
}

void verify_integrated_poller() {
  init_failed = false;
  failed = false;
  http_status = 200;
  response = R"({"id":0,"voltage":214.2})";
  IdfReadOnlyTransport transport(fake_clock);
  CandidatePoller poller;
  poller.configure({Model::PRO_EM50, Mode::EM1, "192.0.2.178",
                    true, true, 0, -1}, 80,
      {"shellyproem50-001122334455", "001122334455", true});
  http_status = 200;
  assert(poller.refresh(transport));
  assert(poller.current(clock_value + 100).valid);
  http_status = 503;
  assert(!poller.refresh(transport));
  assert(!poller.current(clock_value + 201).valid);
}

int main() {
  verify_get_and_bounds();
  verify_failure_and_digest();
  verify_integrated_poller();
  std::cout << "SHELLY_IDF_ADAPTER_NATIVE=PASS mock IDF get bounds auth\n";
}
