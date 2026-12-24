#include "alarm_manager.h"
#include "usp_review464_ui.h"
#include <cassert>
#include <cstring>
#include <iostream>
#include <vector>

std::vector<std::string> alarm_test_effects;
uint32_t alarm_test_millis = 0;
unsigned rings = 0;
void alarm_test_event(uint8_t) { ++rings; }
extern bool alarm_mock_fail_read;
namespace esphome {
AlarmTestStorage alarm_test_storage;
ESPPreferences preferences_instance;
ESPPreferences *global_preferences = &preferences_instance;
}
using esphome::usp_alarm::AlarmManager;
using usp_alarm_schedule::Store;

/** Load a malformed record as if the panel had just restarted. */
void verify_bad_record(const Store &record) {
  auto &storage = esphome::alarm_test_storage;
  storage = {};
  storage.present = true;
  std::memcpy(storage.committed.data(), &record, sizeof(record));
  AlarmManager manager;
  manager.setup();
  assert(!manager.storage_ok() && manager.restore_state() == AlarmManager::RestoreState::Invalid);
  assert(!manager.slot(0).enabled && !manager.slot(1).enabled && !manager.slot(2).enabled);
  assert(storage.saves == 0 && rings == 0);
  assert(std::strstr(usp_review464_ui::alarm_status(1, manager, false), "восстановить"));
  assert(!manager.configure(0, "30:90", 127, true));
  assert(manager.restore_state() == AlarmManager::RestoreState::Invalid);
  alarm_mock_fail_read = true;
  assert(!manager.configure(0, "08:15", 62, true));
  assert(manager.restore_state() == AlarmManager::RestoreState::Invalid);
  alarm_mock_fail_read = false;
  assert(manager.configure(0, "08:15", 62, true));
  assert(manager.storage_ok() && manager.restore_state() == AlarmManager::RestoreState::Ready);
  AlarmManager reboot;
  reboot.setup();
  assert(reboot.slot(0).enabled && reboot.time_text(0) == "08:15");
  assert(reboot.restore_state() == AlarmManager::RestoreState::Ready && rings == 0);
}

int main() {
  AlarmManager fresh;
  fresh.setup();
  assert(fresh.storage_ok() && fresh.restore_state() == AlarmManager::RestoreState::Ready);
  alarm_mock_fail_read = true;
  AlarmManager unreadable;
  unreadable.setup();
  assert(!unreadable.storage_ok() && unreadable.restore_state() == AlarmManager::RestoreState::ReadError);
  alarm_mock_fail_read = false;
  Store record{};
  record.magic ^= 1;
  verify_bad_record(record);
  record = {}; ++record.version;
  verify_bad_record(record);
  record = {}; record.slots[1].weekdays = 2;
  verify_bad_record(record);
  std::cout << "alarm recovery OK\n";
}
