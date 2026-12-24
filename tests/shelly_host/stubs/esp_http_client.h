#pragma once
#include <functional>
#include <string>
#include <vector>
using esp_err_t = int;
constexpr int ESP_OK = 0, ESP_FAIL = -1, HTTP_EVENT_ON_DATA = 1;
constexpr int HTTP_METHOD_GET = 0, HTTP_AUTH_TYPE_DIGEST = 1;
struct esp_http_client_event_t {
  int event_id, data_len;
  void *user_data, *data;
};
struct esp_http_client_config_t {
  const char *url;
  int method, timeout_ms;
  const char *user_agent;
  esp_err_t (*event_handler)(esp_http_client_event_t *);
  void *user_data;
  int buffer_size, buffer_size_tx;
  const char *username, *password;
  int auth_type;
};
struct TestHttp { esp_http_client_config_t config; };
using esp_http_client_handle_t = TestHttp *;
inline std::function<void()> request_hook;
inline std::vector<std::string> requested_urls;
inline auto esp_http_client_init(const esp_http_client_config_t *config) {
  return new TestHttp{*config};
}
inline int esp_http_client_perform(TestHttp *client) {
  const std::string url = client->config.url;
  requested_urls.push_back(url);
  if (request_hook) {
    auto action = std::move(request_hook);
    request_hook = {};
    action();
  }
  const int id = url.back() == '1' ? 1 : 0;
  std::string body = "{\"id\":" + std::to_string(id) +
      ",\"voltage\":230,\"current\":1,\"act_power\":230}";
  esp_http_client_event_t event{HTTP_EVENT_ON_DATA,
      static_cast<int>(body.size()), client->config.user_data, body.data()};
  return client->config.event_handler(&event);
}
inline int esp_http_client_get_status_code(TestHttp *) { return 200; }
inline void esp_http_client_cleanup(TestHttp *client) { delete client; }
