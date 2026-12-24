#include "usp_mains_header.h"
#include "usp_power_timeline.h"
#include "usp_ui_i18n_0_115_107.h"

#include <array>
#include <cassert>
#include <cmath>
#include <iostream>
#include <string>

void test_source_confidence() {
  using usp_power_timeline::background;
  using usp_power_timeline::UNCONFIRMED;
  using usp_power_timeline::HOME_GREEN;
  using usp_power_timeline::POWER_GREEN;
  assert(background(false, HOME_GREEN) == UNCONFIRMED);
  assert(background(false, POWER_GREEN) == UNCONFIRMED);
  assert(background(true, HOME_GREEN) == HOME_GREEN);
  assert(background(true, POWER_GREEN) == POWER_GREEN);
  assert(UNCONFIRMED != HOME_GREEN && UNCONFIRMED != POWER_GREEN);
}

void test_localized_quality() {
  const std::array<std::string, 3> stale = {
      "Застаріло", "Устарело", "Stale"};
  const std::array<std::string, 3> cached = {
      "Кешовані", "Кэшированные", "Cached"};
  const std::array<std::string, 3> waiting = {
      "Очікування", "Ожидание", "Waiting"};
  for (uint8_t lang = 0; lang < 3; ++lang) {
    using usp_ui_i18n::compact_outage_status;
    assert(compact_outage_status(true, true, true, true, 2, lang)
           == stale[lang]);
    assert(compact_outage_status(true, true, false, false, 2, lang)
           == cached[lang]);
    assert(compact_outage_status(true, false, false, false, 0, lang)
           == waiting[lang]);
  }
}

void test_unavailable_mains() {
  using usp_mains_header::present;
  using usp_mains_header::Severity;
  auto offline = present(true, true, 3, false, false, true, false, 224.0F);
  assert(offline.text == "--");
  assert(offline.severity == Severity::Unavailable);
  auto invalid = present(true, true, 3, false, true, false, false, NAN);
  assert(invalid.text == "--");
  assert(invalid.background == offline.background);
  auto connected = present(true, true, 3, false, true, true, false, 224.0F);
  assert(connected.text == "224V");
  assert(connected.background != offline.background);
}

int main() {
  test_source_confidence();
  test_localized_quality();
  test_unavailable_mains();
  std::cout << "R43314_OFFLINE_CONFIDENCE450_NATIVE=PASS "
               "home_power_gray=1 languages=3 stale_cached_waiting=1 "
               "offline_mains_not_zero=1\n";
}
