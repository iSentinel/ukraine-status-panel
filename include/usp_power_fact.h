#pragma once
// Remembers what the mains really did today, in five-minute steps, for the
// "plan / actual" comparison on the Power page. Steps without a Shelly
// reading stay "no data"; nothing is guessed.
//
// The meter is fed from the mains, so in a power cut it goes silent instead
// of reporting zero volts. When it is back it says when it was switched on;
// CutFinder then turns the silence before that moment into a power cut.

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <string>

#include "usp_mains_state.h"

namespace usp_power_fact {

using usp_mains_state::State;

constexpr int SLOT_MINUTES = 5;
constexpr int SLOTS = 24 * 60 / SLOT_MINUTES;
constexpr uint32_t MAGIC = 0x46414354;  // "FACT"

/** One day as stored in flash: two bits per step. */
struct Day {
  uint32_t magic{MAGIC};
  uint32_t date{0};  // 20261224 for 24 December 2026.
  std::array<uint8_t, SLOTS / 4> packed{};
};
static_assert(sizeof(Day) == 80, "Stored day layout changed");

struct Totals {
  int on{0};
  int off{0};
  int unknown{0};
};

constexpr uint32_t date_key(int year, int month, int day) {
  return static_cast<uint32_t>(year * 10000 + month * 100 + day);
}

class Recorder {
 public:
  const Day &day() const { return this->day_; }

  /** Accept a stored day only when it was written by this code. */
  bool restore(const Day &stored) {
    if (stored.magic != MAGIC) return false;
    this->day_ = stored;
    return true;
  }

  State at(int slot) const {
    if (slot < 0 || slot >= SLOTS) return State::UNKNOWN;
    const int value = (this->day_.packed[slot / 4] >> (slot % 4 * 2)) & 3;
    return value > 2 ? State::UNKNOWN : static_cast<State>(value);
  }

  /** Clear yesterday's data at midnight. Returns true when it did. */
  bool roll(uint32_t date) {
    if (this->day_.date == date) return false;
    this->day_ = Day{};
    this->day_.date = date;
    return true;
  }

  /**
   * Add one reading. An outage inside a step wins over "power is on", so
   * a short outage stays visible. Returns true when the picture changed.
   */
  bool record(uint32_t date, int minute, State state) {
    const bool rolled = this->roll(date);
    const int slot = minute / SLOT_MINUTES;
    if (minute < 0 || slot >= SLOTS || state <= this->at(slot)) return rolled;
    uint8_t &cell = this->day_.packed[slot / 4];
    const int shift = slot % 4 * 2;
    cell = static_cast<uint8_t>((cell & ~(3 << shift)) |
                                (static_cast<int>(state) << shift));
    return true;
  }

  /** Mark a finished power cut; both minutes belong to this date. */
  bool record_cut(uint32_t date, int from_minute, int to_minute) {
    bool changed = false;
    for (int slot = from_minute / SLOT_MINUTES; slot <= to_minute / SLOT_MINUTES; ++slot)
      changed |= this->record(date, slot * SLOT_MINUTES, State::OFF);
    return changed;
  }

  /** Minute when the last step with a reading ends, 0 when there is none. */
  int known_until() const {
    for (int slot = SLOTS - 1; slot >= 0; --slot)
      if (this->at(slot) != State::UNKNOWN) return (slot + 1) * SLOT_MINUTES;
    return 0;
  }

  /** Minutes of each kind from midnight up to now. */
  Totals totals(int minute_now) const {
    Totals result;
    for (int slot = 0; slot < SLOTS && slot * SLOT_MINUTES < minute_now; ++slot) {
      const State state = this->at(slot);
      int &sum = state == State::ON    ? result.on
                 : state == State::OFF ? result.off
                                       : result.unknown;
      sum += SLOT_MINUTES;
    }
    return result;
  }

 private:
  Day day_{};
};

/** A power cut in seconds of the ordinary clock; empty when to is 0. */
struct Cut {
  uint32_t from{0};
  uint32_t to{0};
};

/** Finds the power cut that switched the meter itself off. */
class CutFinder {
 public:
  /**
   * now         - time of this reading.
   * known_until - end of the last reading saved before the panel restarted
   *               (0 = none); used only until the first reading with power.
   * powered_at  - when power switched the meter on, 0 = other or unknown.
   * Without an earlier reading the start of the cut is unknown, so nothing
   * is reported.
   */
  Cut observe(State state, uint32_t now, uint32_t known_until, uint32_t powered_at) {
    if (this->last_on_ == 0) this->last_on_ = std::min(known_until, now);
    if (state != State::ON) return {};
    Cut cut;
    if (this->last_on_ != 0 && powered_at > this->last_on_ && powered_at <= now)
      cut = {this->last_on_, powered_at};
    this->last_on_ = now;
    return cut;
  }

 private:
  uint32_t last_on_{0};
};

inline CutFinder &cut_finder() {
  static CutFinder instance;
  return instance;
}

inline Recorder &recorder() {
  static Recorder instance;
  return instance;
}

/** One line under the bars, for example "Факт: є 14:20 · нема 2:10". */
inline std::string summary(const Totals &totals, unsigned language) {
  static constexpr const char *const NONE[] = {
      "Факт: немає даних Shelly", "Факт: нет данных Shelly",
      "Actual: no Shelly data"};
  static constexpr const char *const FORMAT[] = {
      "Факт: є %d:%02d · нема %d:%02d · без даних %d:%02d",
      "Факт: есть %d:%02d · нет %d:%02d · без данных %d:%02d",
      "Actual: on %d:%02d · off %d:%02d · no data %d:%02d"};
  const unsigned lang = language < 3 ? language : 0;
  if (totals.on + totals.off == 0) return NONE[lang];
  char text[112];
  std::snprintf(text, sizeof(text), FORMAT[lang], totals.on / 60,
                totals.on % 60, totals.off / 60, totals.off % 60,
                totals.unknown / 60, totals.unknown % 60);
  return text;
}

/** Short names at the right end of the two bars. */
inline const char *bar_name(bool actual, unsigned language) {
  static constexpr const char *const NAMES[2][3] = {
      {"План", "План", "Plan"}, {"Факт", "Факт", "Real"}};
  return NAMES[actual ? 1 : 0][language < 3 ? language : 0];
}

}  // namespace usp_power_fact
