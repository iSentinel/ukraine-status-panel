#pragma once
// Host test double for the subset of ESP-IDF esp_http_client.h we use.
#include <cstdint>

using esp_err_t = int;
inline constexpr esp_err_t ESP_OK = 0;
inline constexpr esp_err_t ESP_FAIL = -1;
inline constexpr int HTTP_EVENT_ON_DATA = 2;
inline constexpr int HTTP_METHOD_GET = 0;
inline constexpr int HTTP_AUTH_TYPE_DIGEST = 4;

struct esp_http_client_event_t {
  int event_id{0};
  void *user_data{nullptr};
  void *data{nullptr};
  int data_len{0};
};

struct esp_http_client_config_t {
  const char *url{nullptr};
  int method{0};
  bool disable_auto_redirect{false};
  int timeout_ms{0};
  const char *user_agent{nullptr};
  esp_err_t (*event_handler)(esp_http_client_event_t *){nullptr};
  void *user_data{nullptr};
  int buffer_size{0};
  int buffer_size_tx{0};
  const char *username{nullptr};
  const char *password{nullptr};
  int auth_type{0};
};

struct test_http_client;
using esp_http_client_handle_t = test_http_client *;

esp_http_client_handle_t esp_http_client_init(
    const esp_http_client_config_t *config);
esp_err_t esp_http_client_perform(esp_http_client_handle_t client);
int esp_http_client_get_status_code(esp_http_client_handle_t client);
esp_err_t esp_http_client_cleanup(esp_http_client_handle_t client);
