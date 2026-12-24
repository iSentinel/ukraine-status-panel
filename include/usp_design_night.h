#pragma once
// E10: night mode.
//
// At night the screen shows only a large dim clock and one status line of
// the selected region on black, with low backlight. Rules:
//  * It is used only when the owner turned it on and the clock is set.
//  * The night window may cross midnight (for example 23:00 to 07:00).
//  * An alert in the own region always brings back the normal screen.
//  * A tap on the night screen shows the normal screen for a short time.

#include <cstdint>

namespace usp_design_night {

constexpr uint32_t kWakeMs = 60000;     // Normal view after a tap.
constexpr float kNightBrightness = 0.10f;
constexpr uint32_t kClockColor = 0x5B6B7A;   // Dim, readable in the dark.
constexpr uint32_t kStatusColor = 0x7A8A99;
constexpr uint32_t kAlertColor = 0xF87171;

/** Keep a stored hour inside 0..23 (anything else becomes `fallback`). */
constexpr int hour_or(int hour, int fallback) {
  return hour >= 0 && hour <= 23 ? hour : fallback;
}

/**
 * True when `minute_of_day` (0..1439) is inside [start_hour, end_hour).
 * Equal start and end means "never".
 */
constexpr bool in_window(int minute_of_day, int start_hour, int end_hour) {
  const int start = start_hour * 60;
  const int end = end_hour * 60;
  if (start == end) return false;
  if (start < end) return minute_of_day >= start && minute_of_day < end;
  return minute_of_day >= start || minute_of_day < end;  // Crosses midnight.
}

/** True while a tap wake-up is still running (safe across millis() wrap). */
constexpr bool woken(uint32_t now_ms, uint32_t until_ms) {
  return static_cast<int32_t>(until_ms - now_ms) > 0;
}

/** The single decision: show the night screen now or not. */
constexpr bool should_show(bool enabled, bool clock_valid, int minute_of_day,
                           int start_hour, int end_hour, bool own_alert,
                           bool is_woken) {
  return enabled && clock_valid && !own_alert && !is_woken &&
         in_window(minute_of_day, start_hour, end_hour);
}

}  // namespace usp_design_night
