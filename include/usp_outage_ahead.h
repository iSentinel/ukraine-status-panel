#pragma once
/** The next outage, looking past midnight into tomorrow's schedule. */

#include <cstdint>
#include <cstdio>
#include <string>

#include "usp_outage_next460.h"

namespace usp_outage_ahead {

constexpr int DAY = 1440;

/** Minutes are counted from today's midnight, so tomorrow starts at 1440. */
struct Interval {
  bool found{false};
  int start{0};
  int end{0};
  int type{0};
};

/** Slot types from the provider: 2 is a definite outage, 3 a possible one. */
constexpr bool wanted(int type, bool possible_too) {
  return type == 2 || (possible_too && type == 3);
}

/** First wanted slot of one day that has not ended by the given minute. */
template <typename Timeline>
Interval first_in_day(const Timeline &day, int minute, bool possible_too) {
  for (size_t i = 0; i < day.count; ++i) {
    const auto &slot = day.slots[i];
    if (wanted(slot.type, possible_too) && slot.end_min > minute)
      return {true, slot.start_min, slot.end_min, slot.type};
  }
  return {};
}

/** Tomorrow counts only when its schedule is confirmed. */
template <typename View>
Interval first(const View &view, int minute, bool possible_too) {
  Interval result = first_in_day(view.timeline, minute, possible_too);
  if (!view.tomorrow.valid || !view.tomorrow.confirmed) return result;
  if (!result.found) {
    result = first_in_day(view.tomorrow, 0, possible_too);
    result.start += DAY;
    result.end += DAY;
    return result;
  }
  // An outage that lasts over midnight is stored as two halves: join them.
  if (result.end == DAY && view.tomorrow.count > 0) {
    const auto &slot = view.tomorrow.slots[0];
    if (slot.start_min == 0 && slot.type == result.type)
      result.end += slot.end_min;
  }
  return result;
}

/** Home: count down to the next change today or tomorrow. */
template <typename View>
std::string home(const View &view, int minute, uint8_t lang) {
  using usp_outage_next460::Confidence;
  if (usp_outage_next460::confidence(view.timeline, minute) != Confidence::Confirmed)
    return usp_outage_next460::home(view.timeline, minute, lang);
  const auto next = first(view, minute, true);
  if (!next.found) return usp_ui_i18n::compact_outage_no_changes(lang);
  const int change = next.start > minute ? next.start : next.end;
  return usp_ui_i18n::compact_relative_change(change - minute, lang);
}

/** Power: show the hours of the next definite outage today or tomorrow. */
template <typename View>
std::string power(const View &view, int minute, uint8_t lang) {
  using usp_outage_next460::Confidence;
  using usp_power_atomic_text457::localized;
  const bool ready = view.tomorrow.valid && view.tomorrow.confirmed &&
      usp_outage_next460::confidence(view.timeline, minute) == Confidence::Confirmed;
  if (!ready) return usp_outage_next460::power(view, minute, lang);
  const std::string prefix = localized(lang, "Наступне: ", "Следующее: ", "Next: ");
  const auto next = first(view, minute, false);
  if (!next.found)
    return prefix + localized(lang, "сьогодні й завтра немає",
                              "сегодня и завтра нет", "none today or tomorrow");
  char hours[32];
  const int start = next.start % DAY;
  // Midnight at the end of a day stays 24:00, as in the provider's schedule.
  const int end = next.end % DAY == 0 ? DAY : next.end % DAY;
  std::snprintf(hours, sizeof(hours), "%02d:%02d-%02d:%02d",
                start / 60, start % 60, end / 60, end % 60);
  return prefix + (next.start >= DAY
      ? localized(lang, "завтра ", "завтра ", "tomorrow ") : "") + hours;
}

}  // namespace usp_outage_ahead
