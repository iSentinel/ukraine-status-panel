#pragma once
// Warning 30 and 10 minutes before the power goes off by the schedule.
//
// Rules, in plain words:
//  * Each planned outage gives at most two warnings: one when 30 minutes or
//    less are left, and one when 10 minutes or less are left.
//  * Only a fresh schedule that the provider has confirmed counts.
//  * An outage that already goes on is not news. When it continues in the
//    next part of the schedule, also after midnight, it stays one outage.
//  * When the provider moves the outage, the new time is a new outage.
//
// This file only decides and writes the text. The YAML script
// outage_warning_tick opens the window, so all of this can be tested on a
// computer (tests/outage-warning-native.cpp).

#include <cstdint>
#include <cstdio>
#include <string>

#include "usp_outage_ahead.h"

namespace usp_outage_warning {

using usp_outage_ahead::DAY;
using usp_outage_ahead::Interval;

constexpr int FIRST_MINUTES = 30;
constexpr int SECOND_MINUTES = 10;
constexpr uint32_t SHOWN_MS = 60000;  // the window closes after this time
constexpr uint32_t FILL = 0x1E3A5F;
constexpr const char *MELODY = "power:d=8,o=5,b=120:g,p,g,p,e";

/// Owner's choice: which outages are announced.
enum class Mode : uint8_t { OFF = 0, DEFINITE = 1, WITH_POSSIBLE = 2 };

/// Unknown stored values mean the default: definite outages only.
constexpr Mode mode_from(uint8_t stored) {
  return stored <= 2 ? static_cast<Mode>(stored) : Mode::DEFINITE;
}

/// Next outage that starts after `minute`, today or tomorrow. Minutes count
/// from today's midnight, so tomorrow starts at 1440.
template <typename View>
Interval next_start(const View &view, int minute, bool possible_too) {
  Interval current;
  int offset = 0;
  for (const auto *day : {&view.timeline, &view.tomorrow}) {
    if (!day->valid || !day->confirmed) break;
    for (size_t i = 0; i < day->count; ++i) {
      const auto &slot = day->slots[i];
      const int type = static_cast<int>(slot.type);
      if (!usp_outage_ahead::wanted(type, possible_too)) continue;
      const int start = offset + slot.start_min;
      const int end = offset + slot.end_min;
      if (current.found && current.end == start && current.type == type) {
        current.end = end;  // the same outage goes on
        continue;
      }
      if (current.found && current.start > minute) return current;
      current = {true, start, end, type};
    }
    offset = DAY;
  }
  return current.found && current.start > minute ? current : Interval{};
}

/// Remembers which warnings were given for the current outage.
class Reminder {
 public:
  /// True when a warning must be shown now.
  /// `start` is the start of the outage in minutes since 1970: it stays the
  /// same when the day changes. `left` is the time until then in minutes.
  bool due(int64_t start, int left) {
    if (start != this->start_) {
      this->start_ = start;
      this->given_ = 0;
    }
    const uint8_t stage = left <= SECOND_MINUTES ? 2
                        : left <= FIRST_MINUTES ? 1 : 0;
    if (stage <= this->given_) return false;
    this->given_ = stage;
    return true;
  }

 private:
  int64_t start_{0};
  uint8_t given_{0};
};

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

/// First line of the window, for example "Світло вимкнуть через 30 хв".
inline std::string title(const Interval &outage, int minute, unsigned language) {
  static const char *const TEXT[2][3] = {
      {"Світло вимкнуть через ", "Свет отключат через ", "Power goes off in "},
      {"Світло можуть вимкнути через ", "Свет могут отключить через ",
       "Power may go off in "}};
  static const char *const UNIT[3] = {" хв", " мин", " min"};
  return TEXT[outage.type == 2 ? 0 : 1][lang(language)] +
         std::to_string(outage.start - minute) + UNIT[lang(language)];
}

/// Second line: hours of the outage, for example "18:00–22:00".
inline std::string hours(const Interval &outage) {
  const int start = outage.start % DAY;
  const int end = outage.end % DAY;
  char text[24];
  std::snprintf(text, sizeof(text), "%02d:%02d–%02d:%02d", start / 60,
                start % 60, end / 60, end % 60);
  return text;
}

/// Third line: where the time comes from.
inline const char *source(unsigned language) {
  static const char *const TEXT[3] = {"За графіком постачальника",
                                      "По графику поставщика",
                                      "By the provider's schedule"};
  return TEXT[lang(language)];
}

/// The single shared instance used by the YAML script (main loop only).
inline Reminder &reminder() {
  static Reminder instance;
  return instance;
}

}  // namespace usp_outage_warning
