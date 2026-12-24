#pragma once

#include <cstdint>
#include <string>

#include "usp_power_atomic_text457.h"
#include "usp_power_timeline.h"

namespace usp_outage_next460 {

enum class Confidence { Unavailable, Unconfirmed, Confirmed };

/** Use the same data confidence for the chart and its next-change label. */
template <typename Timeline>
constexpr Confidence confidence(const Timeline &timeline, int minute) {
  if (!timeline.valid || minute < 0 || minute >= 1440) {
    return Confidence::Unavailable;
  }
  return timeline.confirmed ? Confidence::Confirmed
                            : Confidence::Unconfirmed;
}

/** On Home, count down to the next possible or definite change. */
template <typename Timeline>
std::string home(const Timeline &timeline, int minute, uint8_t lang) {
  switch (confidence(timeline, minute)) {
    case Confidence::Unavailable: return "--";
    case Confidence::Unconfirmed: return usp_power_timeline::legend(lang, 3);
    case Confidence::Confirmed: break;
  }
  for (size_t index = 0; index < timeline.count; ++index) {
    const auto &slot = timeline.slots[index];
    if ((slot.type != 2 && slot.type != 3) || slot.end_min <= minute) {
      continue;
    }
    const int next = slot.start_min > minute ? slot.start_min : slot.end_min;
    return usp_ui_i18n::compact_relative_change(next - minute, lang);
  }
  return usp_ui_i18n::compact_outage_no_changes(lang);
}

/** On Power, retain the definite-outage interval when it is confirmed. */
template <typename View>
std::string power(const View &view, int minute, uint8_t lang) {
  if (confidence(view.timeline, minute) == Confidence::Unconfirmed) {
    const char *prefix = usp_power_atomic_text457::localized(
        lang, "Наступне: ", "Следующее: ", "Next: ");
    return std::string(prefix) + usp_power_timeline::legend(lang, 3);
  }
  return usp_power_atomic_text457::next(view, minute, lang);
}

}  // namespace usp_outage_next460
