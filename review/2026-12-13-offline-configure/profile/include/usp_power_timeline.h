#pragma once

#include <algorithm>
#include <cstdint>

namespace usp_power_timeline {

constexpr uint32_t UNCONFIRMED = 0x34424E;
constexpr uint32_t POWER_GREEN = 0x23543B;
constexpr uint32_t HOME_GREEN = 0x1F8A4C;

struct NowPosition {
  int marker;
  int outline;
};

/** Use the same 00–24 scale and reserve two pixels on either side. */
constexpr NowPosition power_now(int minute) {
  const int bounded = std::clamp(minute, 0, 1440);
  const int marker = std::clamp(20 + 900 * bounded / 1440 - 1, 20, 917);
  return {marker, marker - 2};
}

/** A missing or uncertain schedule cannot confirm the green intervals. */
constexpr uint32_t background(bool confirmed, uint32_t live_color) {
  return confirmed ? live_color : UNCONFIRMED;
}

constexpr const char *legend(unsigned language, unsigned item) {
  constexpr const char *text[4][3] = {
      {"За графіком є", "По графику есть", "Power scheduled"},
      {"Відключення", "Отключение", "Outage"},
      {"Можливе", "Возможно", "Possible outage"},
      {"Не підтверджено", "Не подтверждено", "Unconfirmed"},
  };
  return item < 4 ? text[item][language < 3 ? language : 0] : "";
}

}  // namespace usp_power_timeline
