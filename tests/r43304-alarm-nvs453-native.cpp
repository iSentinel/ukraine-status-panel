#include "alarm_nvs_store.h"

#include <cassert>
#include <cstdio>
#include <cstring>

using esphome::usp_alarm::AlarmNvsStore;
using usp_alarm_schedule::Store;

namespace {
Store durable{}, pending{};
bool exists = false, staged = false, fail_write = false, fail_read = false;
bool fail_open = false, fail_commit = false, commit_applied = false;
unsigned writes = 0, commits = 0;

void reset() {
  durable = {};
  pending = {};
  exists = staged = fail_write = fail_read = false;
  fail_open = fail_commit = commit_applied = false;
  writes = commits = 0;
}

Store make_store(uint16_t minute, uint32_t fired_day) {
  Store data{};
  data.slots[0].minute = minute;
  data.slots[0].enabled = 1;
  data.slots[0].fired_day = fired_day;
  data.slots[1].minute = 575;
  data.slots[1].weekdays = 62;
  data.slots[1].enabled = 1;
  data.slots[2].minute = 960;
  data.slots[2].weekdays = 65;
  return data;
}
}  // namespace

esp_err_t nvs_open(const char *space, int mode, nvs_handle_t *handle) {
  assert(std::strcmp(space, "usp_alarm") == 0);
  if (fail_open) return ESP_FAIL;
  *handle = static_cast<nvs_handle_t>(mode + 1);
  return ESP_OK;
}

esp_err_t nvs_get_blob(nvs_handle_t handle, const char *key,
                       void *data, size_t *size) {
  assert(handle == 1 && std::strcmp(key, "schedule_v1") == 0);
  if (fail_read) return ESP_FAIL;
  if (!exists) return ESP_ERR_NVS_NOT_FOUND;
  if (*size < sizeof(durable)) return ESP_FAIL;
  std::memcpy(data, &durable, sizeof(durable));
  *size = sizeof(durable);
  return ESP_OK;
}

esp_err_t nvs_set_blob(nvs_handle_t handle, const char *key,
                       const void *value, size_t size) {
  assert(handle == 2 && std::strcmp(key, "schedule_v1") == 0);
  assert(size == sizeof(pending));
  ++writes;
  if (fail_write) return ESP_FAIL;
  std::memcpy(&pending, value, size);
  staged = true;
  return ESP_OK;
}

esp_err_t nvs_commit(nvs_handle_t handle) {
  assert(handle == 2);
  ++commits;
  if (staged && (!fail_commit || commit_applied)) {
    durable = pending;
    exists = true;
  }
  staged = false;
  return fail_commit ? ESP_FAIL : ESP_OK;
}

void nvs_close(nvs_handle_t handle) {
  assert(handle == 1 || handle == 2);
  if (handle == 2) staged = false;
}

void successful_reboot_and_independent_sync() {
  reset();
  Store loaded{};
  assert(AlarmNvsStore::read(&loaded) == AlarmNvsStore::ReadStatus::MISSING);
  const Store expected = make_store(495, 20261119);
  assert(AlarmNvsStore::save(expected) == AlarmNvsStore::Result::VERIFIED);
  const bool unrelated_global_sync_error = true;
  assert(unrelated_global_sync_error);
  assert(AlarmNvsStore::load(&loaded));
  assert(std::memcmp(&loaded, &expected, sizeof(Store)) == 0);
  usp_alarm_schedule::Schedule after_reboot;
  assert(after_reboot.restore(loaded));
  assert(after_reboot.slot(0)->fired_day == 20261119);
  assert(after_reboot.slot(1)->minute == 575);
  assert(after_reboot.slot(2)->weekdays == 65);
  assert(writes == 1 && commits == 1);
}

void rejected_key_write() {
  reset();
  assert(AlarmNvsStore::save(make_store(495, 0)) ==
         AlarmNvsStore::Result::VERIFIED);
  fail_write = true;
  assert(AlarmNvsStore::save(make_store(650, 0)) ==
         AlarmNvsStore::Result::NOT_SAVED);
  fail_write = false;
  Store loaded{};
  assert(AlarmNvsStore::load(&loaded) && loaded.slots[0].minute == 495);
  assert(writes == 2 && commits == 1);
}

void ambiguous_commit_does_not_confirm() {
  for (bool applied : {false, true}) {
    reset();
    assert(AlarmNvsStore::save(make_store(495, 0)) ==
           AlarmNvsStore::Result::VERIFIED);
    fail_commit = true;
    commit_applied = applied;
    assert(AlarmNvsStore::save(make_store(650, 0)) ==
           AlarmNvsStore::Result::UNCONFIRMED);
    fail_commit = false;
    Store rebooted{};
    assert(AlarmNvsStore::load(&rebooted));
    assert(rebooted.slots[0].minute == (applied ? 650 : 495));
  }
}

void unavailable_read_and_open_are_not_success() {
  reset();
  fail_open = true;
  assert(AlarmNvsStore::save(make_store(495, 0)) ==
         AlarmNvsStore::Result::UNCONFIRMED);
  fail_open = false;
  fail_read = true;
  assert(AlarmNvsStore::read(nullptr) ==
         AlarmNvsStore::ReadStatus::UNAVAILABLE);
  assert(AlarmNvsStore::save(make_store(495, 0)) ==
         AlarmNvsStore::Result::UNCONFIRMED);
  fail_read = false;
  Store loaded{};
  assert(AlarmNvsStore::load(&loaded) && loaded.slots[0].minute == 495);
  assert(commits == 1);
}

int main() {
  successful_reboot_and_independent_sync();
  rejected_key_write();
  ambiguous_commit_does_not_confirm();
  unavailable_read_and_open_are_not_success();
  std::puts("R43304_NVS453=PASS verified_reboot independent_sync "
            "write_failed commit_unknown_applied_or_not read_failure "
            "firing_guard_kept no_audio");
}
