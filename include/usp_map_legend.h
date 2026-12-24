#pragma once
// Colour legend and alert count for the maps.

#include <cstddef>
#include <cstdint>
#include <string>

#include "usp_alert_region_colors.h"

namespace usp_map_legend {

struct Entry {
  uint8_t state;  // Same region state codes as on the map.
  const char *text[3];
};

// Only colours that differ on the map get a row.
constexpr Entry ENTRIES[] = {
    {4, {"Ракети", "Ракеты", "Missiles"}},
    {64, {"Балістика", "Баллистика", "Ballistic"}},
    {16, {"Тривога / КАБ", "Тревога / КАБ", "Alert / bombs"}},
    {2, {"БПЛА / загроза", "БПЛА / угроза", "Drones / threat"}},
    {32, {"Вибухи", "Взрывы", "Explosions"}},
    {1, {"Немає тривоги", "Нет тревоги", "No alert"}},
    {0, {"Немає даних", "Нет данных", "No data"}},
};
constexpr size_t COUNT = sizeof(ENTRIES) / sizeof(ENTRIES[0]);

/** Regions with an alert. 0 is "no data" and 1 is "clear". */
template<class States>
size_t alerts(const States &states, size_t regions) {
  size_t count = 0;
  for (size_t index = 0; index < regions; ++index)
    if (states[index] != 0 && states[index] != 1) ++count;
  return count;
}

/**
 * May the count be shown? `live` is 1 for current data, 2 for old data and
 * 0 for none. Old data still warns about alerts, but its "no alerts" is not
 * shown: a new alert could have started since then.
 */
template<class States>
bool known(int live, const States &states, size_t regions) {
  return live == 1 || (live == 2 && alerts(states, regions) != 0);
}

/**
 * Map title with the count. Without data there is no number to show.
 * "+" means at least one more alert whose region was not recognised.
 */
inline std::string title(const char *name, bool have_data, size_t count,
                         bool partial = false) {
  std::string text = name;
  if (!have_data) return text;
  return text + ": " + std::to_string(count) + (partial ? "+" : "");
}

}  // namespace usp_map_legend
