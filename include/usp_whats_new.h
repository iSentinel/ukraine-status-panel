#pragma once
// "What is new": a short list that is shown once after an update.
//
// HOW TO ADD NEWS FOR A NEW FIRMWARE
//  1. Add 1 to NEWS_ID. A firmware without news keeps the old number.
//  2. Replace the lines in text(), in all three languages. At most four
//     lines, at most 58 letters each: more does not fit into the window.
//
// The panel keeps the last number that the owner has closed with the button.
// Until then the window opens once after every start.
//
// Plain C++: tested on a computer (tests/whats-new-native.cpp).

#include <cstdint>
#include <string>

namespace usp_whats_new {

constexpr uint16_t NEWS_ID = 1;
constexpr uint32_t SHOWN_MS = 180000;  // the window closes after this time
constexpr uint32_t FILL = 0x1E3A5F;  // lighter than the button

/// True while the owner has not seen the news of this firmware.
constexpr bool unseen(uint16_t seen) { return seen < NEWS_ID; }

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

/// First line of the window with the version, for example "0.115.483-dev".
inline std::string title(const char *version, unsigned language) {
  static const char *const TEXT[3] = {"Що нового у версії ",
                                      "Что нового в версии ",
                                      "What is new in version "};
  return std::string(TEXT[lang(language)]) + version;
}

/// The changes, one in each line.
inline const char *text(unsigned language) {
  static const char *const TEXT[3] = {
      "Тривоги: якщо одна служба мовчить, дані дає інша\n"
      "Попередження за 30 і 10 хвилин до вимкнення світла\n"
      "Сторінка «ПК»: показники комп'ютера з програми AIDA64\n"
      "Налаштування нового є на вебсторінці панелі",
      "Тревоги: если одна служба молчит, данные даёт другая\n"
      "Предупреждение за 30 и 10 минут до отключения света\n"
      "Страница «ПК»: показания компьютера из программы AIDA64\n"
      "Настройки нового есть на веб-странице панели",
      "Alerts: when one service is silent, another one is used\n"
      "Warning 30 and 10 minutes before the power goes off\n"
      "Page \"PC\": readings of your computer from AIDA64\n"
      "The new settings are on the web page of the panel"};
  return TEXT[lang(language)];
}

}  // namespace usp_whats_new
