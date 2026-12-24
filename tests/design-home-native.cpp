// Checks for tests/design-home-native.py. This file is appended to
// the copied HistoryStore methods, so it starts outside any namespace.
#include "usp_design_alert_list.h"
#include "usp_design_night.h"
#include "usp_design_region_strip.h"

#include <cstdio>
#include <string>

namespace {

int failures = 0;

#define CHECK(condition)                                         \
  do {                                                           \
    if (!(condition)) {                                          \
      std::printf("FAIL line %d: %s\n", __LINE__, #condition);   \
      ++failures;                                                \
    }                                                            \
  } while (0)

using esphome::usp_history::EventType;
using esphome::usp_history::HistoryStore;
namespace strip = usp_design_region_strip;

void test_history_start() {
  HistoryStore store;
  CHECK(store.threat_since(14) == 0);                // Empty history.
  store.push(EventType::THREAT, 14, 1, 1000);        // Clear.
  store.push(EventType::THREAT, 14, 2, 2000);        // Drones start.
  store.push(EventType::ENERGY, 14, 1, 2500);        // Other event type.
  store.push(EventType::THREAT, 26, 4, 2600);        // Other region.
  store.push(EventType::THREAT, 14, 16, 3000);       // Becomes air alert.
  CHECK(store.threat_since(14) == 2000);             // One continuous alert.
  CHECK(store.threat_since(26) == 2600);
  store.push(EventType::THREAT, 14, 1, 4000);        // All clear.
  CHECK(store.threat_since(14) == 0);
  store.push(EventType::THREAT, 14, 4, 5000);        // A new alert.
  CHECK(store.threat_since(14) == 5000);
  for (uint32_t i = 0; i < 40; ++i)                  // Ring buffer wraps.
    store.push(EventType::THREAT, 14, 4, 6000 + i);
  CHECK(store.threat_since(14) == 6008);             // Oldest kept event.
}

void test_levels_and_styles() {
  CHECK(strip::level_of(false, true, 4) == strip::Level::NO_DATA);
  CHECK(strip::level_of(true, false, 4) == strip::Level::NO_DATA);
  CHECK(strip::level_of(true, true, 0) == strip::Level::NO_DATA);
  CHECK(strip::level_of(true, true, 1) == strip::Level::CALM);
  CHECK(strip::level_of(true, true, 2) == strip::Level::WARNING);
  CHECK(strip::level_of(true, true, 8) == strip::Level::WARNING);
  for (int state : {4, 16, 32, 64, 128})
    CHECK(strip::level_of(true, true, state) == strip::Level::ALERT);
  CHECK(strip::level_of(true, true, 2, 2) == strip::Level::ALERT);  // Red.
  CHECK(strip::level_of(true, true, 2, 1) == strip::Level::WARNING);
  CHECK(strip::style_of(strip::Level::ALERT).fill == strip::kAlert.fill);
  CHECK(strip::style_of(strip::Level::CALM).text == strip::kCalm.text);
}

void test_duration() {
  CHECK(strip::duration(0, 5000, 0).empty());
  CHECK(strip::duration(5000, 0, 0).empty());
  CHECK(strip::duration(6000, 5000, 0).empty());
  CHECK(strip::duration(1000, 1030, 0) == "<1 хв");
  CHECK(strip::duration(1000, 1000 + 47 * 60, 1) == "47 мин");
  CHECK(strip::duration(1000, 1000 + 65 * 60, 2) == "1 h 05 min");
  CHECK(strip::duration(1000, 1000 + 125 * 60, 0) == "2 год 05 хв");
}

void test_texts() {
  auto calm = strip::present("Київ", "x", true, true, 1, 0, 9000, 0);
  CHECK(calm.text == "Київ\nТривоги немає");
  CHECK(calm.level == strip::Level::CALM);
  auto seen = strip::present("Київ", "x", true, true, 1, 0, 9000, 0, 0,
                             "помічено: БПЛА");
  CHECK(seen.text == "Київ\nТривоги немає · помічено: БПЛА");
  CHECK(seen.level == strip::Level::CALM);
  auto none = strip::present("Kyiv", "Missile", false, true, 4, 0, 9000, 2);
  CHECK(none.text == "Kyiv\nNo data");
  auto alert = strip::present("Київ", "Тривога", true, true, 16, 1000, 1000 + 47 * 60, 0);
  CHECK(alert.text == "Київ\nТривога · 47 хв");
  CHECK(alert.style.fill == strip::kAlert.fill);
  auto unknown_start = strip::present("Киев", "Ракеты", true, true, 4, 0, 9000, 1);
  CHECK(unknown_start.text == "Киев\nРакеты");  // No start: no duration.
  auto drones = strip::present("Kyiv", "Drone", true, true, 2, 100, 100 + 600, 2);
  CHECK(drones.text == "Kyiv\nDrone · 10 min");
  CHECK(drones.level == strip::Level::WARNING);
  CHECK(strip::present(nullptr, nullptr, true, true, 1, 0, 0, 7).text == "\nNo alert");
  // The night screen shows the same words on one line.
  CHECK(strip::one_line(alert.text.c_str()) == "Київ · Тривога · 47 хв");
  CHECK(strip::one_line("") == "");
  CHECK(strip::one_line(nullptr) == "");
}

const char *test_name(size_t index) {
  static const char *const kNames[] = {"A", "B", "C", "D", "E", "F"};
  return kNames[index];
}
const char *test_kind(int state) { return state == 4 ? "Rockets" : "Drone"; }

void test_alert_list() {
  namespace list = usp_design_alert_list;
  const int none[6] = {1, 1, 1, 1, 1, 1};
  auto empty = list::build(none, 6, 2, 0, test_name, test_kind, "5 хв");
  CHECK(empty.text[0] == "Немає активних тривог");
  CHECK(empty.text[1].empty() && empty.text[2].empty() && !empty.own_first);
  // A region without a confirmed state must never read as an all-clear.
  const int unsure[6] = {0, 1, 1, 0, 1, 1};
  auto partial = list::build(unsure, 6, 2, 0, test_name, test_kind, "5 хв");
  CHECK(partial.text[0] == "Немає повних даних" && !partial.own_first);
  const int some[6] = {1, 4, 1, 2, 1, 1};
  auto own = list::build(some, 6, 3, 2, test_name, test_kind, "12 min");
  CHECK(own.own_first);
  CHECK(own.text[0] == "D · Drone · 12 min");  // Own region first.
  CHECK(own.text[1] == "B · Rockets");
  CHECK(own.text[2].empty());
  auto other = list::build(some, 6, 0, 2, test_name, test_kind, "12 min");
  CHECK(!other.own_first && other.text[0] == "B · Rockets");
  const int many[6] = {4, 4, 2, 4, 2, 1};
  auto full = list::build(many, 6, 99, 1, test_name, test_kind, "");
  CHECK(full.text[0] == "A · Rockets" && full.text[1] == "B · Rockets");
  CHECK(full.text[2] == "Ещё 3 обл. с тревогой");
  const int three[6] = {4, 2, 4, 1, 1, 1};
  auto exact = list::build(three, 6, 99, 2, test_name, test_kind, "");
  CHECK(exact.text[2] == "C · Rockets");  // Exactly three: no "+N".
}

void test_night() {
  namespace night = usp_design_night;
  CHECK(night::in_window(23 * 60, 23, 7));        // Crosses midnight.
  CHECK(night::in_window(3 * 60, 23, 7));
  CHECK(!night::in_window(7 * 60, 23, 7));        // End is exclusive.
  CHECK(!night::in_window(12 * 60, 23, 7));
  CHECK(night::in_window(13 * 60, 13, 15));       // Same-day window.
  CHECK(!night::in_window(15 * 60, 13, 15));
  CHECK(!night::in_window(5 * 60, 5, 5));         // Empty window.
  CHECK(night::hour_or(24, 23) == 23 && night::hour_or(-1, 7) == 7);
  CHECK(night::hour_or(6, 7) == 6);
  CHECK(night::woken(1000, 2000) && !night::woken(2000, 2000));
  CHECK(night::woken(0xFFFFFF00U, 0x00000100U));  // millis() wrap.
  CHECK(night::should_show(true, true, 0, 23, 7, false, false));
  CHECK(!night::should_show(false, true, 0, 23, 7, false, false));
  CHECK(!night::should_show(true, false, 0, 23, 7, false, false));
  CHECK(!night::should_show(true, true, 0, 23, 7, true, false));   // Alert.
  CHECK(!night::should_show(true, true, 0, 23, 7, false, true));   // Tap.
}

}  // namespace

int main() {
  test_night();
  test_alert_list();
  test_history_start();
  test_levels_and_styles();
  test_duration();
  test_texts();
  if (failures != 0) {
    std::printf("DESIGN_HOME_NATIVE=FAIL failures=%d\n", failures);
    return 1;
  }
  std::printf("DESIGN_HOME_NATIVE=PASS history levels duration texts alert-list night\n");
  return 0;
}
