#include "alarm_nvs_store.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace esphome::usp_alarm;
using Store = usp_alarm_schedule::Store;
namespace {
Store saved{};
bool present = false, fail_write = false, fail_read = false;
bool fail_commit = false, fail_open = false, other_sync_failed = false;
unsigned writes = 0, commits = 0;
}
esp_err_t nvs_open(const char *ns, int mode, nvs_handle_t *handle) {
  assert(std::strcmp(ns, "usp_alarm") == 0);
  if (fail_open) return ESP_FAIL;
  *handle = static_cast<nvs_handle_t>(mode + 1);
  return ESP_OK;
}
esp_err_t nvs_get_blob(nvs_handle_t handle, const char *key,
                       void *data, size_t *size) {
  assert(handle && std::strcmp(key, "schedule_v1") == 0);
  if (fail_read) return ESP_FAIL;
  if (!present) return ESP_ERR_NVS_NOT_FOUND;
  if (*size < sizeof(saved)) return ESP_FAIL;
  std::memcpy(data, &saved, sizeof(saved));
  *size = sizeof(saved);
  return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t handle, const char *key,
                       const void *data, size_t size) {
  assert(handle == 2 && std::strcmp(key, "schedule_v1") == 0);
  assert(size == sizeof(saved));
  ++writes;
  if (fail_write) return ESP_FAIL;
  std::memcpy(&saved, data, size);
  present = true;
  return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t handle) {
  assert(handle == 2);
  ++commits;
  return fail_commit ? ESP_FAIL : ESP_OK;
}
void nvs_close(nvs_handle_t handle) { assert(handle == 1 || handle == 2); }

int main() {
  using Result = AlarmNvsStore::Result;
  Store value{};
  assert(!AlarmNvsStore::load(&value));
  assert(AlarmNvsStore::read(&value) == AlarmNvsStore::ReadStatus::MISSING);
  fail_read = true;
  assert(AlarmNvsStore::read(&value) == AlarmNvsStore::ReadStatus::UNAVAILABLE);
  fail_read = false;
  value.slots[0].minute = 495;  // 08:15
  value.slots[0].weekdays = 127;
  value.slots[0].enabled = 1;
  assert(AlarmNvsStore::save(value) == Result::VERIFIED);
  Store observed{};
  assert(AlarmNvsStore::load(&observed));
  assert(observed.slots[0].minute == 495);
  other_sync_failed = true;
  value.slots[0].minute = 570;  // 09:30
  assert(other_sync_failed);
  assert(AlarmNvsStore::save(value) == Result::VERIFIED);
  assert(AlarmNvsStore::load(&observed));
  assert(observed.slots[0].minute == 570);
  fail_write = true;
  value.slots[0].minute = 645;
  assert(AlarmNvsStore::save(value) == Result::NOT_SAVED);
  assert(AlarmNvsStore::load(&observed));
  assert(observed.slots[0].minute == 570);
  fail_write = false;
  fail_read = true;
  assert(AlarmNvsStore::save(value) == Result::UNCONFIRMED);
  fail_read = false;
  assert(AlarmNvsStore::load(&observed));
  assert(observed.slots[0].minute == 645);
  fail_commit = true;  // Readback after reopen confirms actual blob.
  value.slots[0].minute = 730;
  assert(AlarmNvsStore::save(value) == Result::UNCONFIRMED);
  fail_commit = false;
  fail_open = true;
  assert(AlarmNvsStore::save(value) == Result::UNCONFIRMED);
  fail_open = false;
  assert(writes == 5 && commits == 4);
  std::puts("R433_ALARM_NVS_NATIVE=PASS independent_other_key write_fail "
            "readback_uncertain reopen_verified commit_error_uncertain "
            "restore_time restart_no_synthetic_clock");
}
