#pragma once
// Panel-side Spotify helpers: the sleep timer and what to do with the music
// when an air-raid alert starts in the home region.
//
// This file only decides *what* to do. The YAML script spotify_extras_tick
// sends the actual Pause or Volume command through the existing Spotify
// controls, once per second at most, and reports back whether it was taken.
// Nothing here talks to the network, so it can be tested on a computer.
#include <cstddef>
#include <cstdint>
#include <cstdio>

namespace usp_spotify_extras {

/// What the panel does with Spotify when an alert starts in the home region.
enum class AlertAction : uint8_t { NOTHING = 0, PAUSE = 1, QUIETER = 2 };

/// Volume used by "Quieter", in percent.
constexpr uint8_t QUIET_VOLUME = 15;
/// Marker for "no volume saved" or "volume not known".
constexpr uint8_t NO_VOLUME = 255;
/// How many times (one per second) a refused command is tried again.
constexpr uint8_t MAX_ATTEMPTS = 10;
/// Sleep timer choices in minutes; 0 means "off". A tap picks the next one.
constexpr uint16_t SLEEP_CHOICES[] = {0, 15, 30, 60, 90};
constexpr uint32_t MS_PER_MINUTE = 60000;

/// Facts about the panel and the player, collected once per second.
struct Facts {
  bool known{false};      // false when the player state could not be read
  bool alert{false};      // air-raid alert in the home region right now
  bool playing{false};    // Spotify is playing on the active device
  uint8_t volume{NO_VOLUME};  // current volume in percent, if known
  AlertAction action{AlertAction::NOTHING};
};

/// One command to send now. At most one of the two is set.
struct Step {
  bool pause{false};
  bool set_volume{false};
  uint8_t volume{0};
  bool any() const { return this->pause || this->set_volume; }
};

/// Turn a stored setting into a valid choice (unknown values mean "nothing").
inline AlertAction alert_action_from(uint8_t stored) {
  return stored <= 2 ? static_cast<AlertAction>(stored) : AlertAction::NOTHING;
}

/// The choice after `current`: nothing -> pause -> quieter -> nothing.
inline AlertAction next_alert_action(AlertAction current) {
  return alert_action_from((static_cast<uint8_t>(current) + 1U) % 3U);
}

/// The sleep timer choice after `current`; unknown values restart the list.
inline uint16_t next_sleep_minutes(uint16_t current) {
  constexpr size_t count = sizeof(SLEEP_CHOICES) / sizeof(SLEEP_CHOICES[0]);
  for (size_t i = 0; i + 1 < count; ++i) {
    if (SLEEP_CHOICES[i] == current) return SLEEP_CHOICES[i + 1];
  }
  return SLEEP_CHOICES[0];
}

/**
 * True when there is a confirmed alert in the home region. The same rule as
 * the clock and full-screen captions: live data, a supported region, and a
 * state that is neither "unknown" (0) nor "no alert" (1).
 */
inline bool home_alert(uint8_t live_state, bool valid, bool supported, uint8_t state) {
  return live_state == 1 && valid && supported && state > 1;
}

/// Counts down to a pause. Uses millis()-style time that may wrap around.
class SleepTimer {
 public:
  /// Start the timer for `minutes` (0 turns it off).
  void set(uint16_t minutes, uint32_t now) {
    this->active_ = minutes > 0;
    this->chosen_ = minutes;
    this->deadline_ = now + minutes * MS_PER_MINUTE;
  }
  /// Button tap: move to the next choice and start counting from now.
  uint16_t cycle(uint32_t now) {
    const uint16_t next = next_sleep_minutes(this->active_ ? this->chosen_ : 0);
    this->set(next, now);
    return next;
  }
  /// Whole minutes left, rounded up; 0 when the timer is off.
  uint16_t minutes_left(uint32_t now) const {
    if (!this->active_) return 0;
    const int32_t left = static_cast<int32_t>(this->deadline_ - now);
    if (left <= 0) return 1;  // due on the next tick
    return static_cast<uint16_t>((static_cast<uint32_t>(left) + MS_PER_MINUTE - 1) / MS_PER_MINUTE);
  }
  /// True once when the time is up; the timer then turns itself off.
  bool take_due(uint32_t now) {
    if (!this->active_ || static_cast<int32_t>(now - this->deadline_) < 0) return false;
    this->active_ = false;
    return true;
  }

 private:
  uint32_t deadline_{0};
  uint16_t chosen_{0};
  bool active_{false};
};

/**
 * Remembers the alert state and the one command waiting to be sent.
 * Call tick() once per second; send the returned Step; then call sent().
 */
class Rules {
 public:
  SleepTimer &sleep() { return this->sleep_; }

  /// Decide what to send now, given the latest facts.
  Step tick(const Facts &facts, uint32_t now) {
    if (!facts.known) return {};
    if (this->sleep_.take_due(now) && facts.playing) this->queue_({true, false, 0});
    if (facts.alert != this->alert_) {
      this->alert_ = facts.alert;
      this->queue_(facts.alert ? this->alert_started_(facts) : this->alert_ended_());
    }
    if (this->pending_.pause && !facts.playing) this->clear_();  // already paused
    return this->attempts_left_ ? this->pending_ : Step{};
  }

  /// Report whether the Spotify controls took the command. A refused command
  /// is tried again on the next ticks, up to MAX_ATTEMPTS times in total.
  void sent(bool accepted) {
    if (accepted || this->attempts_left_ <= 1) {
      this->clear_();
      return;
    }
    --this->attempts_left_;
  }

 private:
  Step alert_started_(const Facts &facts) {
    if (!facts.playing) return {};
    if (facts.action == AlertAction::PAUSE) return {true, false, 0};
    const bool can_lower = facts.volume <= 100 && facts.volume > QUIET_VOLUME;
    if (facts.action != AlertAction::QUIETER || !can_lower) return {};
    this->saved_volume_ = facts.volume;  // put it back when the alert ends
    return {false, true, QUIET_VOLUME};
  }

  Step alert_ended_() {
    if (this->saved_volume_ == NO_VOLUME) return {};
    const Step step{false, true, this->saved_volume_};
    this->saved_volume_ = NO_VOLUME;
    return step;
  }

  void queue_(const Step &step) {
    if (!step.any()) return;
    this->pending_ = step;  // the newest command replaces an older one
    this->attempts_left_ = MAX_ATTEMPTS;
  }

  void clear_() {
    this->pending_ = {};
    this->attempts_left_ = 0;
  }

  SleepTimer sleep_{};
  Step pending_{};
  uint8_t attempts_left_{0};
  uint8_t saved_volume_{NO_VOLUME};
  bool alert_{false};
};

/// The single shared instance used by the YAML scripts (main loop only).
inline Rules &rules() {
  static Rules instance;
  return instance;
}

/// Pick the text for the panel language: 0 Ukrainian, 1 Russian, 2 English.
inline const char *pick(unsigned lang, const char *ua, const char *ru, const char *en) {
  return lang == 1 ? ru : (lang == 2 ? en : ua);
}

/// Button text such as "Sleep timer: 25 min" or "Sleep timer: off".
inline void sleep_text(char *out, size_t size, unsigned lang, uint16_t minutes_left) {
  const char *title = pick(lang, "Таймер сну", "Таймер сна", "Sleep timer");
  if (minutes_left == 0) {
    std::snprintf(out, size, "%s: %s", title, pick(lang, "вимк", "выкл", "off"));
    return;
  }
  std::snprintf(out, size, "%s: %u %s", title, static_cast<unsigned>(minutes_left),
                pick(lang, "хв", "мин", "min"));
}

/// Button text such as "During alert: pause".
inline void alert_text(char *out, size_t size, unsigned lang, AlertAction action) {
  const char *title = pick(lang, "Під час тривоги", "При тревоге", "During alert");
  const char *value = pick(lang, "нічого", "ничего", "nothing");
  if (action == AlertAction::PAUSE) value = pick(lang, "пауза", "пауза", "pause");
  if (action == AlertAction::QUIETER) value = pick(lang, "тихіше", "тише", "quieter");
  std::snprintf(out, size, "%s: %s", title, value);
}

/// Text of the "Like" button: "Liked" when the track is in Liked Songs.
inline const char *like_text(unsigned lang, bool saved) {
  return saved ? pick(lang, "Вподобано", "В любимых", "Liked")
               : pick(lang, "Вподобати", "Нравится", "Like");
}

/// Background of the "Like" button: green when liked, the usual dark blue otherwise.
inline uint32_t like_color(bool saved) { return saved ? 0x166534 : 0x16263A; }

}  // namespace usp_spotify_extras
