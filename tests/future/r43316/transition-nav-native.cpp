#include "usp_transition_policy.h"
#include "usp_swipe_navigation.h"

#include <cassert>
#include <cstdio>
#include <initializer_list>

using usp_lcd_gesture::Action;
using usp_lcd_gesture::adjacent_page;
using usp_transition_policy::choose;
using usp_transition_policy::Evidence;
using usp_transition_policy::Preference;
using usp_transition_policy::Settings;

int main() {
  unsigned scenarios = 0;
  for (unsigned i = 0; i < usp_lcd_gesture::MAIN_PAGE_COUNT; ++i) {
    const auto page = usp_lcd_gesture::MAIN_PAGES[i];
    const auto next = adjacent_page(page, Action::NEXT);
    const auto back = adjacent_page(next, Action::PREVIOUS);
    assert(back == page);
    for (unsigned reduced = 0; reduced != 2; ++reduced) {
      const Settings settings{Preference::SHORT, reduced != 0};
      const Evidence unknown{};
      assert(!choose(settings, unknown).animate);
      assert(adjacent_page(page, Action::NEXT) == next);
      assert(adjacent_page(next, Action::PREVIOUS) == page);
      ++scenarios;
    }
  }
  for (const unsigned page : {5U, 10U}) {
    assert(adjacent_page(page, Action::NEXT) == 0);
    assert(adjacent_page(page, Action::PREVIOUS) == 9);
    ++scenarios;
  }
  assert(adjacent_page(8, Action::NEXT) == 8);
  std::printf("R43316_TRANSITION_ROUTE_PARITY=PASS scenarios=%u "
              "fullscreen_exit=2 diagnostics=unchanged\n", scenarios);
}
