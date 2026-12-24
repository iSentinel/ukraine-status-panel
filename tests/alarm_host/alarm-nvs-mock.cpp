#include "nvs.h"
#include "esphome/core/preferences.h"
#include <cassert>
#include <cstring>
#include <string>
extern std::vector<std::string> alarm_test_effects;
bool alarm_mock_fail_read = false;
bool alarm_mock_fail_commit = false;
esp_err_t nvs_open(const char *name, int mode, nvs_handle_t *handle) {
  assert(std::strcmp(name, "usp_alarm") == 0);
  *handle = static_cast<nvs_handle_t>(mode + 1);
  return ESP_OK;
}
esp_err_t nvs_get_blob(nvs_handle_t handle, const char *key,
                       void *value, size_t *size) {
  const auto &state = esphome::alarm_test_storage;
  assert(handle && std::strcmp(key, "schedule_v1") == 0);
  if (alarm_mock_fail_read) return ESP_FAIL;
  if (!state.present) return ESP_ERR_NVS_NOT_FOUND;
  if (*size != state.committed.size()) return ESP_FAIL;
  std::memcpy(value, state.committed.data(), *size);
  return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t handle, const char *key,
                       const void *value, size_t size) {
  auto &state = esphome::alarm_test_storage;
  assert(handle == 2 && std::strcmp(key, "schedule_v1") == 0);
  assert(size == state.committed.size());
  ++state.saves;
  alarm_test_effects.push_back("SAVE");
  if (!state.save_ok) return ESP_FAIL;
  std::memcpy(state.committed.data(), value, size);
  state.present = true;
  return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t handle) {
  assert(handle == 2);
  auto &state = esphome::alarm_test_storage;
  ++state.commits;
  alarm_test_effects.push_back("COMMIT");
  return alarm_mock_fail_commit ? ESP_FAIL : ESP_OK;
}
void nvs_close(nvs_handle_t handle) {
  assert(handle == 1 || handle == 2);
}
