#pragma once

#include <algorithm>

namespace usp_timeline_marker463 {

constexpr int HOME_TRACK_X = 18;
constexpr int HOME_TRACK_WIDTH = 360;
constexpr int HOME_MARKER_WIDTH = 3;
constexpr int MINUTES_PER_DAY = 1440;

/** Center the mark while keeping the whole line inside the Home track. */
constexpr int home_x(int minute) {
  const int day_minute = std::clamp(minute, 0, MINUTES_PER_DAY);
  const int center = HOME_TRACK_X + HOME_TRACK_WIDTH * day_minute /
                                    MINUTES_PER_DAY;
  return std::clamp(center - HOME_MARKER_WIDTH / 2, HOME_TRACK_X,
                    HOME_TRACK_X + HOME_TRACK_WIDTH - HOME_MARKER_WIDTH);
}

}  // namespace usp_timeline_marker463
