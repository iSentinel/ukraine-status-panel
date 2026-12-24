#pragma once
// UA/RU/EN texts for fuel prices: the line in the quick settings shade and
// the columns of the "Fuel prices" window.
// Row order: 0 = Ukrainian, 1 = Russian, 2 = English (same as ui_language).
// Every letter used here is in the panel fonts usp_i18n_18 and _20.
//
// This file only builds text. The YAML scripts put it on the screen.

#if __has_include("esphome/components/usp_fuel/fuel_table.h")
#include "esphome/components/usp_fuel/fuel_table.h"
#else
#include "fuel_table.h"  // Desktop tests.
#endif

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>

namespace usp_fuel_text {

using esphome::usp_fuel::Fuel;
using esphome::usp_fuel::FuelTable;
using esphome::usp_fuel::FUEL_COUNT;

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

/** Column title of one fuel, the same in every language. */
inline const char *fuel_title(Fuel fuel) {
  static const char *const kTitles[FUEL_COUNT] = {"А-95+", "А-95", "А-92",
                                                  "ДП", "Газ"};
  return kTitles[static_cast<size_t>(fuel)];
}

/** Price as on the site: 7450 -> "74,50"; 0 gives "-". */
inline std::string price(uint16_t kopecks) {
  if (kopecks == 0) return "-";
  char text[12];
  std::snprintf(text, sizeof(text), "%u,%02u", kopecks / 100U, kopecks % 100U);
  return text;
}

/** Price change: 30 -> " +0,30", -125 -> " -1,25", 0 gives "". */
inline std::string change(int32_t kopecks) {
  if (kopecks == 0) return "";
  const unsigned value = static_cast<unsigned>(std::abs(kopecks));
  char text[16];
  std::snprintf(text, sizeof(text), " %c%u,%02u", kopecks > 0 ? '+' : '-',
                value / 100U, value % 100U);
  return text;
}

/** What the panel knows about fuel prices right now. */
struct Input {
  bool valid{false};      // A table is available.
  bool supported{true};   // Minfin has a page for the region.
  bool fetch_ok{true};    // The last download worked.
  const FuelTable *current{nullptr};
  const FuelTable *previous{nullptr};  // nullptr when there is no older date.
};

/** Shade line: "Пальне: А-95 від 74,50 · ДП від 86,90 · Газ від 56,84". */
inline std::string shade_line(const Input &input, unsigned language) {
  static const char *const kTitle[3] = {"Пальне: ", "Топливо: ", "Fuel: "};
  static const char *const kFrom[3] = {" від ", " от ", " from "};
  static const char *const kNoPage[3] = {
      "Мінфін не публікує ціни для вашої області",
      "Минфин не публикует цены для вашей области",
      "Minfin has no prices for your region"};
  static const char *const kFailed[3] = {"не вдалося завантажити ціни",
                                         "не удалось загрузить цены",
                                         "could not load prices"};
  static const char *const kLoading[3] = {"завантаження цін...",
                                          "загрузка цен...", "loading prices..."};
  const unsigned l = lang(language);
  std::string text = kTitle[l];
  if (!input.supported) return text + kNoPage[l];
  if (!input.valid || input.current == nullptr)
    return text + (input.fetch_ok ? kLoading[l] : kFailed[l]);
  bool first = true;
  for (Fuel fuel : {Fuel::A95, Fuel::DIESEL, Fuel::LPG}) {
    const uint16_t lowest = input.current->lowest(fuel);
    if (lowest == 0) continue;
    if (!first) text += " · ";
    text += std::string(fuel_title(fuel)) + kFrom[l] + price(lowest);
    first = false;
  }
  return text;
}

/** Window title with the date of the prices. */
inline std::string window_title(const Input &input, unsigned language) {
  static const char *const kTitle[3] = {"Ціни на пальне", "Цены на топливо",
                                        "Fuel prices"};
  std::string text = kTitle[lang(language)];
  if (input.current != nullptr && input.current->date[0] != '\0')
    text += std::string(" · ") + input.current->date;
  return text;
}

/** Names column: title and one operator per line. */
inline std::string names_column(const Input &input, unsigned language) {
  static const char *const kTitle[3] = {"Мережа", "Сеть", "Network"};
  std::string text = kTitle[lang(language)];
  if (input.current == nullptr) return text;
  for (size_t row = 0; row < input.current->count; ++row)
    text += std::string("\n") + input.current->rows[row].name;
  return text;
}

/** One fuel column: title, then "74,50 +0,30" per operator. */
inline std::string price_column(const Input &input, Fuel fuel) {
  std::string text = fuel_title(fuel);
  if (input.current == nullptr) return text;
  const FuelTable &now = *input.current;
  for (size_t row = 0; row < now.count; ++row) {
    text += "\n" + price(now.rows[row].kopecks[static_cast<size_t>(fuel)]);
    if (input.previous != nullptr)
      text += change(esphome::usp_fuel::price_change(now, *input.previous, row, fuel));
  }
  return text;
}

/** Source note under the table (Minfin asks for a link to its site). */
inline std::string source_note(const Input &input, unsigned language) {
  static const char *const kNote[3] = {
      "Дані: Мінфін, minfin.com.ua · середні ціни мереж в області",
      "Данные: Минфин, minfin.com.ua · средние цены сетей в области",
      "Data: Minfin, minfin.com.ua · average network prices in the region"};
  static const char *const kSince[3] = {" · зміна від ", " · изменение с ",
                                        " · change since "};
  const unsigned l = lang(language);
  std::string text = kNote[l];
  if (input.previous != nullptr && input.previous->date[0] != '\0')
    text += std::string(kSince[l]) + input.previous->date;
  return text;
}

}  // namespace usp_fuel_text
