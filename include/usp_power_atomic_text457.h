#pragma once
/** Pure text and quality mapping for one atomic PowerViewFrame. */

#include <cstdint>
#include <cstdio>
#include <string>

#include "usp_ui_i18n_0_115_107.h"
#include "usp_ui_power_quality_palette457.h"

namespace usp_power_atomic_text457 {

inline const char *localized(uint8_t lang, const char *ua,
                             const char *ru, const char *en) {
  return lang == 0 ? ua : (lang == 1 ? ru : en);
}

template <typename View>
std::string group(const View &view, uint8_t lang) {
  const auto prefix = localized(lang, "Група ", "Группа ", "Group ");
  return std::string(prefix) + view.group_label;
}

template <typename View>
std::string status(const View &view, uint8_t lang) {
  if (!view.configured)
    return localized(lang, "Не налаштовано", "Не настроено", "Not configured");
  if (!view.timeline.valid)
    return localized(lang, "Очікування", "Ожидание", "Waiting");
  if (view.stale)
    return localized(lang, "Застарілі дані", "Устаревшие данные", "Stale data");
  if (!view.fetch_ok)
    return localized(lang, "Кешовані дані", "Кэшированные данные", "Cached data");
  constexpr const char *states[5][3] = {
    {"Невідомо", "Неизвестно", "Unknown"},
    {"Очікується графік", "Ожидается график", "Waiting for schedule"},
    {"Графік активний", "График активен", "Schedule active"},
    {"Екстрені відключення", "Экстренные отключения", "Emergency outages"},
    {"Без відключень", "Без отключений", "No outages"},
  };
  const auto index = static_cast<uint8_t>(view.today_status);
  return states[index <= 4 ? index : 0][lang <= 2 ? lang : 2];
}

template <typename View>
std::string summary(const View &view, uint8_t lang) {
  if (!view.configured)
    return localized(lang, "Оберіть групу кнопками - / +",
                     "Выберите группу кнопками - / +",
                     "Select a group with - / +");
  if (!view.timeline.valid)
    return localized(lang, "Завантаження графіка...",
                     "Загрузка графика...", "Loading schedule...");
  return usp_ui_i18n::outage_day_summary(
      view.today_definite_minutes,
      view.tomorrow_valid ? view.tomorrow_definite_minutes : -1, lang);
}

template <typename View>
std::string next(const View &view, int minute, uint8_t lang) {
  const std::string prefix = localized(lang, "Наступне: ", "Следующее: ", "Next: ");
  if (!view.timeline.valid || minute < 0 || minute >= 1440)
    return prefix + "--";
  for (size_t i = 0; i < view.timeline.count; ++i) {
    const auto &slot = view.timeline.slots[i];
    if (slot.type != 2 || slot.end_min <= minute) continue;
    char value[32];
    std::snprintf(value, sizeof(value), "%02d:%02d-%02d:%02d",
                  slot.start_min / 60, slot.start_min % 60,
                  slot.end_min / 60, slot.end_min % 60);
    return prefix + value;
  }
  return prefix + localized(lang, "сьогодні немає", "сегодня нет", "none today");
}

template <typename View>
std::string provider(const View &view, uint8_t lang) {
  if (!view.configured)
    return localized(lang, "Yasno · не налаштовано",
                     "Yasno · не настроено", "Yasno · not configured");
  if (!view.timeline.valid)
    return localized(lang, "Yasno · очікування",
                     "Yasno · ожидание", "Yasno · waiting");
  if (view.stale)
    return localized(lang, "Yasno · застарілий кеш",
                     "Yasno · устаревший кэш", "Yasno · stale cache");
  if (!view.fetch_ok)
    return localized(lang, "Yasno · кеш", "Yasno · кэш", "Yasno · cached");
  return usp_ui_i18n::yasno_live_status(lang);
}

template <typename View>
uint32_t provider_color(const View &view) {
  using usp_ui_power_quality_palette457::Quality;
  const auto quality = !view.configured ? Quality::NOT_CONFIGURED
      : (view.timeline.valid && !view.stale && view.fetch_ok
         ? Quality::LIVE : Quality::CACHED_OR_STALE);
  return usp_ui_power_quality_palette457::color(quality);
}

template <typename View>
std::string updated(const View &view, uint8_t lang) {
  const auto prefix = localized(lang, "Оновлено: ", "Обновлено: ", "Updated: ");
  return prefix + (view.provider_updated.empty() ? "--" : view.provider_updated);
}

inline const char *refresh(uint8_t lang) {
  return localized(lang, "Оновити", "Обновить", "Refresh");
}

}  // namespace usp_power_atomic_text457
