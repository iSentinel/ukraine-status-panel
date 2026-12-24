#pragma once
#include "usp_alarm_ui.h"
#include "usp_forecast_view_types.h"
#include <algorithm>
#include <cmath>
#include <cstdio>

namespace usp_review464_ui {
/** Both screens show the same recovery message until a verified save. */
template<typename Manager>
const char *alarm_status(uint8_t lang, const Manager &manager, bool enabled) {
  if (manager.restore_state() == Manager::RestoreState::ReadError)
    return usp_alarm_ui::pick(lang, "Не вдалося прочитати будильники",
                              "Не удалось прочитать будильники", "Alarms could not be read");
  if (manager.restore_state() == Manager::RestoreState::Invalid)
    return usp_alarm_ui::pick(lang, "Не вдалося відновити будильники",
                              "Не удалось восстановить будильники", "Alarms could not be restored");
  return usp_alarm_ui::status(lang, manager.storage_ok(), manager.error_code(),
                              manager.clock_valid(), manager.active(), enabled);
}

/** Describe observed temperatures across the 24-hour plot in the user's language. */
inline std::string hourly_range(const usp_forecast_view::View &view) {
  size_t count = 0;
  float low = 0, high = 0;
  for (const auto &point : view.points) {
    if (!point.available || !std::isfinite(point.temperature)) continue;
    low = count ? std::min(low, point.temperature) : point.temperature;
    high = count ? std::max(high, point.temperature) : point.temperature;
    ++count;
  }
  if (!count)
    return usp_alarm_ui::pick(view.language, "Немає погодинних даних",
                              "Нет почасового прогноза", "No hourly forecast");
  const char *period = usp_alarm_ui::pick(view.language, "24 год", "24 ч", "24h");
  char text[48];
  long a = std::lround(low), b = std::lround(high);
  if (a == b) std::snprintf(text, sizeof(text), "%s · %ld°C", period, a);
  else std::snprintf(text, sizeof(text), "%s · %ld .. %ld°C", period, a, b);
  return text;
}
}  // namespace usp_review464_ui
