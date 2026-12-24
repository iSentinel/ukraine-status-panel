#pragma once

#include <cstdint>
#include <string>

namespace usp_room_sensor_health {

enum class State { Missing, Waiting, Live, Failed };

/** Keep quiet absence distinct from a detected sensor or failure. */
constexpr State state(bool detected, bool usable, bool warning) {
  if (warning) return State::Failed;
  if (detected && usable) return State::Live;
  return detected ? State::Waiting : State::Missing;
}

constexpr const char *failure(unsigned language) {
  constexpr const char *text[] = {
      "Помилка датчика", "Ошибка датчика", "Sensor read error"};
  return text[language < 3 ? language : 0];
}

/** Format the last successful reading's age without using wall time. */
inline std::string last_reading(unsigned language, uint64_t age_ms) {
  language = language < 3 ? language : 0;
  constexpr const char *prefix[] = {"Останнє: ", "Последнее: ", "Last: "};
  constexpr const char *minute[] = {" хв", " мин", " min"};
  constexpr const char *under_minute[] = {"до 1 хв", "до 1 мин", "under 1 min"};
  constexpr const char *over_day[] = {"понад добу", "больше суток", "over 24 h"};
  if (age_ms < 60000) return std::string(prefix[language]) + under_minute[language];
  if (age_ms > 24ULL * 60 * 60000) return std::string(prefix[language]) + over_day[language];
  return std::string(prefix[language]) + std::to_string(age_ms / 60000) + minute[language];
}

}  // namespace usp_room_sensor_health
