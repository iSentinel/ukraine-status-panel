#pragma once

#include "usp_room_period.h"

namespace usp_room_period_text {

using usp_room_period::Period;

struct View {
  const char *history;
  const char *note;
  const char *temperature;
  const char *humidity;
  const char *left;
};

inline constexpr View VIEWS[4][3] = {
    {
        {"Історія 24 год", "Не зберігається: після перезапуску починається заново", "Температура · 24 год", "Вологість · 24 год", "-24 год"},
        {"История 24 ч", "Не сохраняется: после перезапуска начинается заново", "Температура · 24 ч", "Влажность · 24 ч", "-24 ч"},
        {"24h history", "Not saved: starts again after a restart", "Temperature · 24h", "Humidity · 24h", "-24 h"},
    },
    {
        {"Історія 7 днів", "Агрегована історія · зберігається після перезапуску", "Температура · 7 днів", "Вологість · 7 днів", "-7 днів"},
        {"История 7 дней", "Агрегированная история · сохраняется после перезапуска", "Температура · 7 дней", "Влажность · 7 дней", "-7 дней"},
        {"7-day history", "Aggregated history · persists after restart", "Temperature · 7d", "Humidity · 7d", "-7 d"},
    },
    {
        {"Історія 30 днів", "Агрегована історія · зберігається після перезапуску", "Температура · 30 днів", "Вологість · 30 днів", "-30 днів"},
        {"История 30 дней", "Агрегированная история · сохраняется после перезапуска", "Температура · 30 дней", "Влажность · 30 дней", "-30 дней"},
        {"30-day history", "Aggregated history · persists after restart", "Temperature · 30d", "Humidity · 30d", "-30 d"},
    },
    {
        {"Історія 1 року", "Агрегована історія · зберігається після перезапуску", "Температура · 1 рік", "Вологість · 1 рік", "-1 рік"},
        {"История 1 года", "Агрегированная история · сохраняется после перезапуска", "Температура · 1 год", "Влажность · 1 год", "-1 год"},
        {"1-year history", "Aggregated history · persists after restart", "Temperature · 1y", "Humidity · 1y", "-1 y"},
    },
};

constexpr unsigned language_index(unsigned language) {
  return language < 2 ? language : 2;
}

constexpr const View &view(unsigned language, Period period) {
  return VIEWS[static_cast<unsigned>(usp_room_period::sanitize(
      static_cast<unsigned>(period)))][language_index(language)];
}

constexpr const char *button(Period period) {
  switch (usp_room_period::sanitize(static_cast<unsigned>(period))) {
    case Period::HOURS_24:
      return "24H";
    case Period::DAYS_7:
      return "7D";
    case Period::DAYS_30:
      return "30D";
    case Period::YEAR_1:
      return "1Y";
  }
  return "24H";
}

}  // namespace usp_room_period_text
