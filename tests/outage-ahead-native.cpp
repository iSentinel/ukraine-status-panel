// Checks of the outage text that looks past midnight.
#include "usp_outage_ahead.h"

#include <array>
#include <cassert>

struct Slot { int type, start_min, end_min; };
struct Timeline {
  bool valid = true, confirmed = true;
  size_t count = 0;
  std::array<Slot, 8> slots{};
  void add(Slot slot) { slots[count++] = slot; }
};
struct View {
  Timeline timeline, tomorrow;
  bool configured = true, tomorrow_valid = true;
  int today_definite_minutes = 0, tomorrow_definite_minutes = 0;
  std::string provider_updated;
};

using usp_ui_i18n::compact_relative_change;
namespace ahead = usp_outage_ahead;

/** Without a confirmed tomorrow the text must be exactly the old one. */
void same_without_tomorrow() {
  View view;
  view.timeline.add({3, 420, 450});
  view.timeline.add({2, 480, 540});
  view.tomorrow.add({2, 60, 120});
  for (int broken = 0; broken < 2; ++broken) {
    view.tomorrow.valid = broken != 0;
    view.tomorrow.confirmed = broken == 0;
    for (uint8_t lang = 0; lang < 3; ++lang)
      for (int minute = -1; minute <= 1440; ++minute) {
        assert(ahead::home(view, minute, lang) ==
               usp_outage_next460::home(view.timeline, minute, lang));
        assert(ahead::power(view, minute, lang) ==
               usp_outage_next460::power(view, minute, lang));
      }
  }
}

/** Today's outages are over: tomorrow's first one is shown. */
void looks_into_tomorrow() {
  View view;
  view.timeline.add({2, 480, 540});
  view.tomorrow.add({3, 60, 120});
  view.tomorrow.add({2, 480, 720});
  assert(ahead::power(view, 500, 2) == "Next: 08:00-09:00");
  assert(ahead::power(view, 540, 2) == "Next: tomorrow 08:00-12:00");
  assert(ahead::power(view, 540, 1) == "Следующее: завтра 08:00-12:00");
  assert(ahead::home(view, 1430, 2) == compact_relative_change(70, 2));
  view.timeline.confirmed = false;
  assert(ahead::power(view, 540, 2) == "Next: Unconfirmed");
}

/** An outage over midnight is one interval, not two. */
void joins_midnight() {
  View view;
  view.timeline.add({2, 1320, 1440});
  view.tomorrow.add({2, 0, 120});
  assert(ahead::power(view, 1200, 2) == "Next: 22:00-02:00");
  assert(ahead::home(view, 1400, 2) == compact_relative_change(160, 2));
  view.tomorrow.slots[0].type = 3;
  assert(ahead::power(view, 1200, 2) == "Next: 22:00-24:00");
  assert(ahead::home(view, 1400, 2) == compact_relative_change(40, 2));
}

/** Both days are known and empty. */
void none_at_all() {
  View view;
  assert(ahead::power(view, 600, 2) == "Next: none today or tomorrow");
  assert(ahead::home(view, 600, 2) == usp_ui_i18n::compact_outage_no_changes(2));
}

/** "0 hours" is shown only for a confirmed schedule. */
void hours_need_a_schedule() {
  View view;
  view.tomorrow_definite_minutes = 90;
  assert(ahead::summary(view, 2) == "Today 0h0m · Tomorrow 1h30m");
  view.timeline.confirmed = view.tomorrow.confirmed = false;
  assert(ahead::summary(view, 2) == "Today -- · Tomorrow --");
  view.timeline.valid = false;
  assert(ahead::summary(view, 2) == "Loading schedule...");
}

/** The time of the last change is local and keeps the right date. */
void local_time_of_change() {
  using ahead::local_stamp;
  assert(local_stamp("2026-12-24T15:39:02+00:00", 7200) == "24.12 17:39");
  assert(local_stamp("2026-12-31T22:05:00Z", 7200) == "01.01 00:05");
  assert(local_stamp("2026-06-01T00:30:00+03:00", 0) == "31.05 21:30");
  assert(local_stamp("2026-06-01T00:30:00+03:00", 10800) == "01.06 00:30");
  assert(local_stamp("yesterday", 7200) == "yesterday");
  View view;
  assert(ahead::updated(view, 1, 7200) == "Обновлено: --");
  view.provider_updated = "2026-12-24T15:39:02+00:00";
  assert(ahead::updated(view, 0, 7200) == "Оновлено: 24.12 17:39");
}

int main() {
  hours_need_a_schedule();
  local_time_of_change();
  same_without_tomorrow();
  looks_into_tomorrow();
  joins_midnight();
  none_at_all();
}
