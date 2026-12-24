// Checks of include/usp_own_alert.h, run by tests/own-alert-native.py.
#include "usp_own_alert.h"

#include <cstdio>

using namespace usp_own_alert;

static int failures = 0;
#define CHECK(value) \
  do { \
    if (!(value)) { ++failures; std::printf("line %d: %s\n", __LINE__, #value); } \
  } while (false)

namespace {

void test_levels() {
  CHECK(level_from(true, true, true, 0) == Level::CLEAR);
  CHECK(level_from(true, true, true, 1) == Level::YELLOW);
  CHECK(level_from(true, true, true, 2) == Level::RED);
  CHECK(level_from(false, true, true, 2) == Level::UNKNOWN);
  CHECK(level_from(true, false, true, 2) == Level::UNKNOWN);
  CHECK(level_from(true, true, false, 0) == Level::UNKNOWN);
  CHECK(mode_from(9) == Mode::ALL && mode_from(1) == Mode::RED_ONLY);
}

void test_normal_night() {
  Watcher w;
  CHECK(w.tick(31, Level::UNKNOWN, Mode::ALL) == Event::NONE);
  CHECK(w.tick(31, Level::CLEAR, Mode::ALL) == Event::NONE);
  CHECK(w.tick(31, Level::YELLOW, Mode::ALL) == Event::YELLOW);
  CHECK(w.tick(31, Level::YELLOW, Mode::ALL) == Event::NONE);  // Once only.
  CHECK(w.tick(31, Level::RED, Mode::ALL) == Event::RED);
  CHECK(w.tick(31, Level::YELLOW, Mode::ALL) == Event::NONE);  // Weaker.
  CHECK(w.tick(31, Level::RED, Mode::ALL) == Event::RED);      // Rises again.
  CHECK(w.tick(31, Level::CLEAR, Mode::ALL) == Event::ALL_CLEAR);
  CHECK(w.tick(31, Level::CLEAR, Mode::ALL) == Event::NONE);
}

void test_missing_data() {
  Watcher w;
  w.tick(31, Level::CLEAR, Mode::ALL);
  CHECK(w.tick(31, Level::RED, Mode::ALL) == Event::RED);
  CHECK(w.tick(31, Level::UNKNOWN, Mode::ALL) == Event::NONE);
  CHECK(w.tick(31, Level::RED, Mode::ALL) == Event::NONE);  // Not a new one.
  CHECK(w.tick(31, Level::UNKNOWN, Mode::ALL) == Event::NONE);
  CHECK(w.tick(31, Level::CLEAR, Mode::ALL) == Event::ALL_CLEAR);
}

void test_start_and_region_change() {
  Watcher w;
  CHECK(w.tick(31, Level::RED, Mode::ALL) == Event::NONE);  // Panel restart.
  CHECK(w.tick(14, Level::YELLOW, Mode::ALL) == Event::NONE);
  CHECK(w.tick(14, Level::RED, Mode::ALL) == Event::RED);
  CHECK(w.tick(3, Level::CLEAR, Mode::ALL) == Event::NONE);  // No all-clear.
  CHECK(w.tick(31, Level::RED, Mode::ALL) == Event::NONE);
  CHECK(w.tick(31, Level::CLEAR, Mode::ALL) == Event::ALL_CLEAR);
}

void test_modes() {
  Watcher w;
  w.tick(31, Level::CLEAR, Mode::RED_ONLY);
  CHECK(w.tick(31, Level::YELLOW, Mode::RED_ONLY) == Event::NONE);
  CHECK(w.tick(31, Level::CLEAR, Mode::RED_ONLY) == Event::NONE);
  CHECK(w.tick(31, Level::RED, Mode::RED_ONLY) == Event::RED);
  CHECK(w.tick(31, Level::YELLOW, Mode::RED_ONLY) == Event::NONE);
  CHECK(w.tick(31, Level::CLEAR, Mode::RED_ONLY) == Event::ALL_CLEAR);
  CHECK(w.tick(31, Level::RED, Mode::OFF) == Event::NONE);
  CHECK(w.tick(31, Level::CLEAR, Mode::OFF) == Event::NONE);
}

void test_sound_and_texts() {
  CHECK(!audible(Event::RED, false, false) && audible(Event::RED, true, true));
  CHECK(!audible(Event::YELLOW, true, true) && audible(Event::YELLOW, true, false));
  CHECK(!audible(Event::ALL_CLEAR, true, true) && !audible(Event::NONE, true, false));
  CHECK(shown_ms(Event::ALL_CLEAR) == CLEAR_SHOWN_MS);
  CHECK(std::string(title(Event::RED, 1)) == "Красный уровень тревоги");
  CHECK(std::string(title(Event::ALL_CLEAR, 7)) == "All clear");
  CHECK(details(Event::YELLOW, "БПЛА", true, 0) == "БПЛА · частина області");
  CHECK(details(Event::RED, "", true, 1) == "часть области");
  CHECK(details(Event::ALL_CLEAR, "БПЛА", true, 0).empty());
  CHECK(sighted_text("БПЛА", 1) == "замечено: БПЛА");
}

}  // namespace

int main() {
  test_levels();
  test_normal_night();
  test_missing_data();
  test_start_and_region_change();
  test_modes();
  test_sound_and_texts();
  std::printf("OWN_ALERT_NATIVE=%s\n", failures == 0 ? "PASS" : "FAIL");
  return failures == 0 ? 0 : 1;
}
