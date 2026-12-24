#include "alarm_nvs_store.h"
#include <cassert>

using esphome::usp_alarm::AlarmNvsStore;
static size_t actual_size = 0;
static esp_err_t read_status = ESP_OK;

esp_err_t nvs_open(const char *, int, nvs_handle_t *handle) {
  *handle = 1;
  return ESP_OK;
}

void nvs_close(nvs_handle_t) {}

/** Model a shorter saved blob and an output buffer too small for a longer one. */
esp_err_t nvs_get_blob(nvs_handle_t, const char *, void *, size_t *size) {
  *size = actual_size;
  return read_status;
}

int main() {
  usp_alarm_schedule::Store store{};
  actual_size = sizeof(store) - 1;
  assert(AlarmNvsStore::read(&store) == AlarmNvsStore::ReadStatus::INVALID_RECORD);
  actual_size = sizeof(store) + 1;
  read_status = ESP_ERR_NVS_INVALID_LENGTH;
  assert(AlarmNvsStore::read(&store) == AlarmNvsStore::ReadStatus::INVALID_RECORD);
  read_status = ESP_FAIL;
  assert(AlarmNvsStore::read(&store) == AlarmNvsStore::ReadStatus::UNAVAILABLE);
}
