// Checks of the warning before an outage (usp_outage_warning.h).
#include "usp_outage_warning.h"

#include <array>
#include <cassert>
#include <cstdio>

namespace warning = usp_outage_warning;
using warning::next_start;

struct Slot { int type, start_min, end_min; };
struct Timeline {
  bool valid = true, confirmed = true;
  size_t count = 0;
  std::array<Slot, 8> slots{};
  void add(Slot slot) { slots[count++] = slot; }
};
struct View { Timeline timeline, tomorrow; };

/** The next start skips an outage that already goes on. */
void finds_the_start() {
  View view;
  view.timeline.add({2, 480, 600});
  view.timeline.add({2, 600, 720});
  view.timeline.add({3, 720, 780});
  view.timeline.add({2, 900, 960});
  const auto first = next_start(view, 470, false);
  assert(first.found && first.start == 480 && first.end == 720);
  assert(next_start(view, 480, false).start == 900);
  // A possible outage after a definite one is another thing to know.
  assert(next_start(view, 600, true).start == 720);
  assert(!next_start(view, 900, true).found);
  view.timeline.confirmed = false;
  assert(!next_start(view, 0, true).found);
}

/** Midnight neither hides an outage nor starts it again. */
void over_midnight() {
  View view;
  view.timeline.add({2, 1320, 1440});
  view.tomorrow.add({2, 0, 120});
  view.tomorrow.add({2, 600, 720});
  const auto joined = next_start(view, 1300, false);
  assert(joined.start == 1320 && joined.end == 1560);
  assert(warning::hours(joined) == "22:00–02:00");
  assert(next_start(view, 1330, false).start == 1440 + 600);
  view.timeline.count = 0;
  assert(next_start(view, 1425, false).start == 1440);
  view.tomorrow.confirmed = false;
  assert(!next_start(view, 1425, false).found);
}

/** Two warnings for one outage, whatever the panel does in between. */
void warns_twice() {
  warning::Reminder reminder;
  constexpr int64_t START = 29000000;
  int shown = 0;
  for (int left = 600; left > 0; --left)
    for (int second = 0; second < 60; ++second)
      if (reminder.due(START, left)) {
        ++shown;
        assert(left == 30 || left == 10);
      }
  assert(shown == 2);
  // The provider moved it: this is a new outage.
  assert(!reminder.due(START + 60, 59) && reminder.due(START + 60, 30));
  // The panel started late: only one warning, not both.
  warning::Reminder late;
  assert(late.due(START, 5) && !late.due(START, 4));
}

void texts() {
  const warning::Interval sure{true, 1080, 1320, 2}, maybe{true, 1080, 1320, 3};
  assert(warning::title(sure, 1050, 0) == "Світло вимкнуть через 30 хв");
  assert(warning::title(maybe, 1070, 1) == "Свет могут отключить через 10 мин");
  assert(warning::title(sure, 1079, 9) == "Power goes off in 1 min");
  assert(warning::mode_from(0) == warning::Mode::OFF);
  assert(warning::mode_from(77) == warning::Mode::DEFINITE);
}

int main() {
  finds_the_start();
  over_midnight();
  warns_twice();
  texts();
  std::puts("rules of the warning: ok");
}
