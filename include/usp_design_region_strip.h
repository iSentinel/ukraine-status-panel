#pragma once
// E1: status strip of the selected region at the top of the Home screen.
//
// The strip answers one question at a glance: "is there an alert where I
// live?". It shows the region name, the current state and, during an alert,
// how long it has lasted. The colour follows the state, but the words always
// say the same thing, so colour is never the only signal.
//
// The strip sits where the device name used to be, so the rest of the
// header keeps its old places. That spot is narrow, so the text has two
// lines: the region name first, then the state and the duration.
//
// This file only builds text and colours. The YAML script puts them on the
// screen.

#include <cstdint>
#include <cstdio>
#include <string>

namespace usp_design_region_strip {

/** How serious the current state is. */
enum class Level : uint8_t { NO_DATA, CALM, WARNING, ALERT };

/** Colours of one level: fill, border and text. */
struct Style {
  uint32_t fill;
  uint32_t border;
  uint32_t text;
};

/** Everything the strip needs to draw. */
struct View {
  std::string text;  // Two lines: "Region\nstate · duration".
  Level level{Level::NO_DATA};
  Style style{};
};

constexpr Style kNoData{0x0C1828, 0x263D57, 0x91A8B2};
constexpr Style kCalm{0x0C1828, 0x263D57, 0xF8FAFC};
constexpr Style kWarning{0x3A3012, 0xFACC15, 0xFDE68A};
constexpr Style kAlert{0x7F1D1D, 0xF87171, 0xFFFFFF};

/** Map any unknown language number to English. */
constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

/**
 * Sort a normalized alert state (see usp_alert_state::normalize).
 * 1 = all clear, 0 = no data, drones and air threat = warning,
 * everything else = alert. An official red level (2) is always an alert,
 * also when only drones are seen.
 */
constexpr Level level_of(bool valid, bool supported, int state,
                         uint8_t official = 0) {
  if (!valid || !supported || state == 0) return Level::NO_DATA;
  if (state == 1) return Level::CALM;
  if (official >= 2) return Level::ALERT;
  if (state == 2 || state == 8) return Level::WARNING;
  return Level::ALERT;
}

constexpr Style style_of(Level level) {
  return level == Level::ALERT ? kAlert
       : level == Level::WARNING ? kWarning
       : level == Level::CALM ? kCalm : kNoData;
}

/**
 * Short duration text: "<1 хв", "47 хв", "1 год 05 хв".
 * Returns an empty string when the start time is unknown.
 */
inline std::string duration(uint32_t since_epoch, uint32_t now_epoch,
                            unsigned language) {
  if (since_epoch == 0 || now_epoch == 0 || now_epoch < since_epoch) return "";
  static const char *const kMin[3] = {"хв", "мин", "min"};
  static const char *const kHour[3] = {"год", "ч", "h"};
  const unsigned l = lang(language);
  const uint32_t minutes = (now_epoch - since_epoch) / 60U;
  char text[32];
  if (minutes == 0) {
    std::snprintf(text, sizeof(text), "<1 %s", kMin[l]);
  } else if (minutes < 60) {
    std::snprintf(text, sizeof(text), "%u %s",
                  static_cast<unsigned>(minutes), kMin[l]);
  } else {
    std::snprintf(text, sizeof(text), "%u %s %02u %s",
                  static_cast<unsigned>(minutes / 60U), kHour[l],
                  static_cast<unsigned>(minutes % 60U), kMin[l]);
  }
  return text;
}

/** Words for the state; `kind` names the threat (usp_alert_rows::kind). */
inline const char *state_word(Level level, const char *kind,
                              unsigned language) {
  static const char *const kClear[3] = {"Тривоги немає", "Тревоги нет",
                                        "No alert"};
  static const char *const kUnknown[3] = {"Немає даних", "Нет данных",
                                          "No data"};
  if (level == Level::CALM) return kClear[lang(language)];
  if (level == Level::NO_DATA) return kUnknown[lang(language)];
  return kind != nullptr ? kind : "";
}

/**
 * Build the strip for the selected region.
 *
 * region      - region name in the current language.
 * kind        - threat name in the current language (usp_alert_rows::kind).
 * valid       - the alert source has a usable answer.
 * supported   - the source understands this region.
 * state       - normalized alert state of the region.
 * since_epoch - when the current alert started (0 = unknown).
 * now_epoch   - current time (0 = clock not set yet).
 * official    - official level: 0 none, 1 yellow, 2 red.
 * note        - short extra words after the state ("" = none): "part of
 *               the region" or a threat seen without an official alert.
 */
inline View present(const char *region, const char *kind, bool valid,
                    bool supported, int state, uint32_t since_epoch,
                    uint32_t now_epoch, unsigned language,
                    uint8_t official = 0, const char *note = "") {
  View view;
  view.level = level_of(valid, supported, state, official);
  view.style = style_of(view.level);
  view.text = region != nullptr ? region : "";
  view.text += "\n";  // The state goes on the second line.
  view.text += state_word(view.level, kind, language);
  if (view.level == Level::ALERT || view.level == Level::WARNING) {
    const std::string lasting = duration(since_epoch, now_epoch, language);
    if (!lasting.empty()) view.text += " · " + lasting;
  }
  if (view.level != Level::NO_DATA && note != nullptr && note[0] != '\0')
    view.text += std::string(" · ") + note;
  return view;
}

/**
 * The strip text on one line: "Region · state · duration".
 * The night screen has room for one wide line, so it uses this form.
 */
inline std::string one_line(const char *text) {
  std::string line = text != nullptr ? text : "";
  const auto split = line.find('\n');
  if (split != std::string::npos) line.replace(split, 1, " · ");
  return line;
}

}  // namespace usp_design_region_strip
