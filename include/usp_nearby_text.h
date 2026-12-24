#pragma once
// UA/RU/EN texts for the "nearest threats" line in the quick settings shade.
// Row order: 0 = Ukrainian, 1 = Russian, 2 = English (same as ui_language).
// Every letter used here is in the panel fonts usp_i18n_18 and _20.
//
// This file only builds text and picks a colour. The YAML script
// refresh_quick_shade puts them on the screen.

#if __has_include("esphome/components/usp_neptun/neptun_nearby.h")
#include "esphome/components/usp_neptun/neptun_nearby.h"
#else
#include "neptun_nearby.h"  // Desktop tests.
#endif

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>

namespace usp_nearby_text {

using esphome::usp_neptun::Approach;
using esphome::usp_neptun::NearbyThreat;
using esphome::usp_neptun::ThreatPointKind;

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

/** Short threat name, for example "БпЛА". */
inline const char *kind_name(ThreatPointKind kind, unsigned language) {
  static const char *const kNames[8][3] = {
      {"БпЛА", "БПЛА", "Drone"},          {"FPV", "FPV", "FPV"},
      {"Розвідник", "Разведчик", "Recon"}, {"Ракета", "Ракета", "Missile"},
      {"Балістика", "Баллистика", "Ballistic"}, {"КАБ", "КАБ", "Glide bomb"},
      {"МіГ-31К", "МиГ-31К", "MiG-31K"},  {"Ціль", "Цель", "Target"},
  };
  const auto index = static_cast<unsigned>(kind);
  return kNames[index < 8 ? index : 7][lang(language)];
}

/** Eight-point compass word for a direction from home. */
inline const char *direction(uint16_t bearing_deg, unsigned language) {
  static const char *const kWords[3][8] = {
      {"Пн", "Пн-Сх", "Сх", "Пд-Сх", "Пд", "Пд-Зх", "Зх", "Пн-Зх"},
      {"С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ"},
      {"N", "NE", "E", "SE", "S", "SW", "W", "NW"},
  };
  const unsigned sector = ((bearing_deg % 360U) * 2U + 45U) / 90U % 8U;
  return kWords[lang(language)][sector];
}

/** One threat: "БпЛА 18 км Пн-Сх, до вас". */
inline std::string describe(const NearbyThreat &item, unsigned language) {
  static const char *const kKm[3] = {"км", "км", "km"};
  static const char *const kTowards[3] = {", до вас", ", к вам", ", towards you"};
  const unsigned l = lang(language);
  char text[96];
  std::snprintf(text, sizeof(text), "%s %ld %s %s%s",
                kind_name(item.point.kind, l), std::lround(item.distance_km),
                kKm[l], direction(item.bearing_deg, l),
                item.approach == Approach::TOWARDS ? kTowards[l] : "");
  return text;
}

/** What the panel knows about nearby threats right now. */
struct Input {
  bool fresh{false};       // NEPTUN answered recently.
  bool home_valid{false};  // The weather city is known.
  uint8_t count{0};
  const NearbyThreat *items{nullptr};
};

/** Main line, for example "Поруч: БпЛА 18 км Пн, до вас · КАБ 64 км Сх". */
inline std::string line(const Input &input, unsigned language) {
  static const char *const kNoHome[3] = {
      "Цілі поруч: оберіть місто погоди, щоб рахувати відстань",
      "Цели рядом: выберите город погоды, чтобы считать расстояние",
      "Nearby threats: choose a weather city to measure distance"};
  static const char *const kNoData[3] = {
      "Цілі поруч: немає свіжих даних", "Цели рядом: нет свежих данных",
      "Nearby threats: no fresh data"};
  static const char *const kNone[3] = {
      "Цілей ближче 300 км немає", "Целей ближе 300 км нет",
      "No threats within 300 km"};
  static const char *const kNear[3] = {"Поруч: ", "Рядом: ", "Nearby: "};
  const unsigned l = lang(language);
  if (!input.home_valid) return kNoHome[l];
  if (!input.fresh) return kNoData[l];
  if (input.count == 0 || input.items == nullptr) return kNone[l];
  std::string text = kNear[l];
  for (uint8_t index = 0; index < input.count; ++index) {
    if (index > 0) text += " · ";
    text += describe(input.items[index], l);
  }
  return text;
}

/** Source and safety note shown under the line (required by NEPTUN). */
inline const char *source_note(unsigned language) {
  static const char *const kNote[3] = {
      "Дані NEPTUN · neptun.in.ua · не є офіційним сповіщенням",
      "Данные NEPTUN · neptun.in.ua · не официальное оповещение",
      "Data: NEPTUN · neptun.in.ua · not an official warning"};
  return kNote[lang(language)];
}

/** Classic text colour: red up to 20 km, yellow up to 50 km. */
inline uint32_t color(const Input &input) {
  using esphome::usp_neptun::NEARBY_CRITICAL_KM;
  using esphome::usp_neptun::NEARBY_WARNING_KM;
  if (!input.home_valid || !input.fresh) return 0x91A8B2;
  if (input.count == 0 || input.items == nullptr) return 0xCBD5E1;
  const float nearest = input.items[0].distance_km;
  if (nearest <= NEARBY_CRITICAL_KM) return 0xF87171;
  if (nearest <= NEARBY_WARNING_KM) return 0xFDE68A;
  return 0xF8FAFC;
}

}  // namespace usp_nearby_text
