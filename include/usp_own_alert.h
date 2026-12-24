#pragma once
// The alert window for the home region: when to show it, what it says and
// whether the buzzer sounds.
//
// Ukraine has two official alert levels: yellow (drones) and red (missiles
// or a mass attack). Rules, in plain words:
//  * The window opens when an official alert starts in the home region, when
//    yellow becomes red, and once more when the alert ends.
//  * It closes by itself; the alert stays visible on the normal screens.
//  * Missing data changes nothing: it is neither an alert nor an all-clear.
//  * Choosing another region is not an event, so it stays silent.
//  * In quiet hours only a red alert sounds. The window is always shown.
//
// This file only decides. The YAML script own_alert_tick draws the window and
// plays the sound, so everything here can be tested on a computer.

#include <cstdint>
#include <string>

namespace usp_own_alert {

/// Official level in the home region.
enum class Level : uint8_t { UNKNOWN = 0, CLEAR = 1, YELLOW = 2, RED = 3 };
/// Owner's choice: which alerts open the window.
enum class Mode : uint8_t { OFF = 0, RED_ONLY = 1, ALL = 2 };
/// What happened just now.
enum class Event : uint8_t { NONE = 0, YELLOW, RED, ALL_CLEAR };

constexpr uint32_t ALERT_SHOWN_MS = 45000;  // window time for an alert
constexpr uint32_t CLEAR_SHOWN_MS = 15000;  // window time for the all-clear

/// Unknown stored values mean "all alerts": the safer reading.
constexpr Mode mode_from(uint8_t stored) {
  return stored <= 2 ? static_cast<Mode>(stored) : Mode::ALL;
}

/// Translate the source answer. `official` is 0 none, 1 yellow, 2 red.
constexpr Level level_from(bool live, bool valid, bool supported,
                           uint8_t official) {
  if (!live || !valid || !supported) return Level::UNKNOWN;
  return official == 0 ? Level::CLEAR
       : official == 1 ? Level::YELLOW : Level::RED;
}

/// True when this level should open the window in this mode.
constexpr bool announced(Level level, Mode mode) {
  if (mode == Mode::OFF) return false;
  return level == Level::RED || (level == Level::YELLOW && mode == Mode::ALL);
}

/// Decide about sound: off by default, red only during quiet hours.
constexpr bool audible(Event event, bool sound_on, bool quiet_hours) {
  if (!sound_on || event == Event::NONE) return false;
  return event == Event::RED || !quiet_hours;
}

/// Remembers the last known level and reports each change once.
class Watcher {
 public:
  /// Call about once per second with the current facts.
  Event tick(uint16_t region, Level level, Mode mode) {
    if (region != this->region_) {  // another region: start over silently
      this->region_ = region;
      this->last_ = Level::UNKNOWN;
      this->owes_clear_ = false;
    }
    if (level == Level::UNKNOWN || level == this->last_) return Event::NONE;
    const Level before = this->last_;
    this->last_ = level;
    if (level == Level::CLEAR) {
      const bool report = this->owes_clear_ && mode != Mode::OFF;
      this->owes_clear_ = false;
      return report ? Event::ALL_CLEAR : Event::NONE;
    }
    if (!announced(level, mode)) return Event::NONE;
    this->owes_clear_ = true;
    // The first answer after a start only sets the scene, and a red alert
    // that turns yellow is not news.
    if (before == Level::UNKNOWN || level < before) return Event::NONE;
    return level == Level::RED ? Event::RED : Event::YELLOW;
  }

 private:
  uint16_t region_{0};
  Level last_{Level::UNKNOWN};
  bool owes_clear_{false};
};

/// Colours of the window.
struct Style {
  uint32_t fill;
  uint32_t text;
};

constexpr Style style(Event event) {
  return event == Event::RED ? Style{0x7F1D1D, 0xFFFFFF}
       : event == Event::YELLOW ? Style{0x5C4A0A, 0xFFFFFF}
                                : Style{0x14532D, 0xFFFFFF};
}

constexpr uint32_t shown_ms(Event event) {
  return event == Event::ALL_CLEAR ? CLEAR_SHOWN_MS : ALERT_SHOWN_MS;
}

/// Buzzer melodies: red is long and urgent, the others are short.
constexpr const char *melody(Event event) {
  return event == Event::RED
             ? "red:d=8,o=6,b=140:c,e,c,e,c,e,c,e,4p,c,e,c,e,c,e,c,e"
       : event == Event::YELLOW ? "yellow:d=8,o=6,b=120:c,p,c,p,c"
                                : "clear:d=8,o=5,b=100:g,e,4c";
}

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

/// Big first line of the window.
inline const char *title(Event event, unsigned language) {
  static const char *const kText[3][3] = {
      {"Жовтий рівень тривоги", "Червоний рівень тривоги", "Відбій тривоги"},
      {"Жёлтый уровень тревоги", "Красный уровень тревоги", "Отбой тревоги"},
      {"Yellow alert", "Red alert", "All clear"}};
  if (event == Event::NONE) return "";
  return kText[lang(language)][static_cast<unsigned>(event) - 1];
}

/// Text of the close button.
inline const char *close_text(unsigned language) {
  static const char *const kText[3] = {"Зрозуміло", "Понятно", "Got it"};
  return kText[lang(language)];
}

/// Short mark for "only some districts of the region have the alert".
inline const char *part_text(unsigned language) {
  static const char *const kText[3] = {"частина області", "часть области",
                                       "part of the region"};
  return kText[lang(language)];
}

/// Shown instead of the threat when the owner only tests the window.
inline const char *test_text(unsigned language) {
  static const char *const kText[3] = {"Перевірка: справжньої тривоги немає",
                                       "Проверка: настоящей тревоги нет",
                                       "Test: there is no real alert"};
  return kText[lang(language)];
}

/// Strip note for a threat seen while there is no official alert.
inline std::string sighted_text(const char *kind, unsigned language) {
  static const char *const kText[3] = {"помічено: ", "замечено: ", "seen: "};
  return std::string(kText[lang(language)]) + (kind != nullptr ? kind : "");
}

/// Third line: the threat seen in the region and how much of it is covered.
/// `kind` may be empty when no threat type is known.
inline std::string details(Event event, const char *kind, bool part,
                           unsigned language) {
  if (event == Event::NONE || event == Event::ALL_CLEAR) return "";
  std::string text = kind != nullptr ? kind : "";
  if (part) {
    if (!text.empty()) text += " · ";
    text += part_text(language);
  }
  return text;
}

/// The single shared instance used by the YAML script (main loop only).
inline Watcher &watcher() {
  static Watcher instance;
  return instance;
}

}  // namespace usp_own_alert
