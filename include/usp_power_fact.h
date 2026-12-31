#pragma once
// Remembers what the mains really did during the last seven days, in
// five-minute steps, next to what the outage schedule promised. It feeds the
// "plan / actual" bars and the outage statistics on the Power page. Steps
// without a Shelly reading stay "no data"; nothing is guessed.
//
// The meter is fed from the mains, so in a power cut it goes silent instead
// of reporting zero volts. When it is back it says when it was switched on;
// CutFinder then turns the silence before that moment into a power cut. Until
// then a silence is only "probably no power".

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
constexpr int DAY_MINUTES = 24 * 60;
constexpr int DAYS = 7;
constexpr int SAVE_MINUTES = 15;
constexpr uint32_t MAGIC = 0x46414332;  // "FAC2"

/** What the schedule promised for one step. */
enum class Plan : uint8_t { UNKNOWN = 0, ON = 1, OFF = 2, POSSIBLE = 3 };

using Steps = std::array<uint8_t, SLOTS / 4>;  // Two bits per step.

/** One day as stored in flash. */
struct Day {
  uint32_t magic{MAGIC};
  uint32_t number{0};  // Days since 1 January 1970 by the local calendar.
  Steps fact{};
  Steps plan{};
};
static_assert(sizeof(Day) == 152, "Stored day layout changed");

/** The record of the first .483 builds: one day, without the schedule. */
struct OldDay {
  uint32_t magic{0};
  uint32_t date{0};  // 20261224 for 24 December 2026.
  Steps fact{};
};
static_assert(sizeof(OldDay) == 80, "Old day layout changed");
constexpr uint32_t OLD_MAGIC = 0x46414354;

/** Minutes of one day or of several days together. */
struct Totals {
  int on{0};
  int off{0};
  int likely{0};  // Part of "off" that is not confirmed yet.
  int unknown{0};
  int compared{0};   // Both the reading and a definite plan are known.
  int matched{0};    // ... and they agree.
  int no_plan{0};    // Outage while no schedule was in force.
  int unplanned{0};  // No power although the schedule promised it.

  void add(const Totals &other) {
    this->on += other.on;
    this->off += other.off;
    this->likely += other.likely;
    this->unknown += other.unknown;
    this->compared += other.compared;
    this->matched += other.matched;
    this->no_plan += other.no_plan;
    this->unplanned += other.unplanned;
  }
};

/** Number of a calendar day; 1 January 1970 is 0. */
constexpr uint32_t day_number(int year, int month, int day) {
  // Counting years from March puts the leap day at the very end of a year.
  const int shifted = month > 2 ? year : year - 1;
  const int from_march = (month + 9) % 12;
  return static_cast<uint32_t>(365 * shifted + shifted / 4 - shifted / 100 +
      shifted / 400 + (153 * from_march + 2) / 5 + day - 1 - 719468);
}

class Recorder {
 public:
  /** Accept a stored day only when it was written by this code. */
  bool restore(const Day &stored) {
    if (stored.magic != MAGIC || stored.number == 0) return false;
    this->days_[stored.number % DAYS] = stored;
    this->today_ = std::max(this->today_, stored.number);
    return true;
  }

  /** Take over the single day saved by the first .483 builds. */
  bool restore_old(const OldDay &old) {
    if (old.magic != OLD_MAGIC || old.date == 0) return false;
    Day day;
    day.number = day_number(old.date / 10000, old.date / 100 % 100, old.date % 100);
    day.fact = old.fact;
    return this->restore(day);
  }

  uint32_t today() const { return this->today_; }

  /** The record of a day, or nullptr when that day was not seen. */
  const Day *find(uint32_t number) const {
    const Day &day = this->days_[number % DAYS];
    return number != 0 && day.number == number ? &day : nullptr;
  }

  State at(uint32_t number, int slot) const {
    const Day *day = this->find(number);
    if (day == nullptr || slot < 0 || slot >= SLOTS) return State::UNKNOWN;
    return static_cast<State>(get_(day->fact, slot));
  }
  State at(int slot) const { return this->at(this->today_, slot); }

  Plan plan_at(uint32_t number, int slot) const {
    const Day *day = this->find(number);
    if (day == nullptr || slot < 0 || slot >= SLOTS) return Plan::UNKNOWN;
    return static_cast<Plan>(get_(day->plan, slot));
  }

  /** Start a new day; the oldest one is dropped. True when it did. */
  bool roll(uint32_t number) {
    if (this->today_ == number) return false;
    this->today_ = number;
    this->open_(number);
    return true;
  }

  /**
   * Add one reading. An outage inside a step wins over "power is on", so
   * a short outage stays visible; a guess gives way to both. Returns true
   * when the picture changed.
   */
  bool record(uint32_t number, int minute, State state) {
    const int slot = minute / SLOT_MINUTES;
    if (minute < 0 || slot >= SLOTS || weight_(state) <= weight_(this->at(number, slot))) return false;
    Day *day = this->open_(number);
    if (day == nullptr) return false;
    this->set_(*day, day->fact, slot, static_cast<int>(state));
    this->urgent_ |= state == State::OFF;
    return true;
  }

  /** Mark a finished power cut; seconds of the local clock since 1970. */
  bool record_cut(int64_t from, int64_t to) { return this->record_span_(from, to, State::OFF); }

  /** The meter is silent: probably a power cut, not confirmed yet. */
  bool record_likely(int64_t from, int64_t to) {
    return this->record_span_(from, to, State::LIKELY_OFF);
  }

  /** The meter has told about the silence, so no guess is needed any more. */
  bool clear_likely() {
    bool changed = false;
    for (Day &day : this->days_)
      for (int slot = 0; slot < SLOTS; ++slot)
        if (get_(day.fact, slot) == static_cast<int>(State::LIKELY_OFF)) {
          this->set_(day, day.fact, slot, 0);
          changed = true;
        }
    this->urgent_ |= changed;
    return changed;
  }

  /**
   * Remember today's schedule. A step that has passed keeps the plan it had
   * at that time; a later change of the schedule only touches the rest of
   * the day. withdrawn - the provider answers, but promises nothing now
   * (emergency outages), so the rest of the day has no plan.
   */
  template <typename Timeline>
  bool record_plan(int minute, const Timeline &timeline, bool withdrawn) {
    Day *day = this->open_(this->today_);
    if (day == nullptr || (!timeline.confirmed && !withdrawn)) return false;
    bool changed = false;
    for (int slot = 0; slot < SLOTS; ++slot) {
      const bool passed = slot < minute / SLOT_MINUTES;
      const int old = get_(day->plan, slot);
      if (passed && (withdrawn || old != 0)) continue;
      const int plan = withdrawn ? 0 : static_cast<int>(promised_(timeline, slot));
      if (plan == old) continue;
      this->set_(*day, day->plan, slot, plan);
      changed = true;
    }
    this->urgent_ |= changed;
    return changed;
  }

  /** Local second when the last step with a reading ends, 0 = none. */
  int64_t known_until() const {
    for (int back = 0; back < DAYS; ++back)
      for (int slot = SLOTS - 1; slot >= 0; --slot)
        if (weight_(this->at(this->today_ - back, slot)) > 1)
          return (static_cast<int64_t>(this->today_ - back) * SLOTS + slot + 1) *
                 SLOT_MINUTES * 60;
    return 0;
  }

  /** Minutes of each kind from midnight up to the given minute. */
  Totals totals(uint32_t number, int until) const {
    Totals sum;
    for (int slot = 0; slot < SLOTS && slot * SLOT_MINUTES < until; ++slot) {
      const State state = this->at(number, slot);
      const Plan plan = this->plan_at(number, slot);
      const bool off = state == State::OFF || state == State::LIKELY_OFF;
      if (state == State::LIKELY_OFF) sum.likely += SLOT_MINUTES;
      (state == State::ON ? sum.on : off ? sum.off : sum.unknown) += SLOT_MINUTES;
      // A guess counts as hours without power, but not against the schedule.
      if (state == State::UNKNOWN || state == State::LIKELY_OFF) continue;
      if (off && plan == Plan::UNKNOWN) sum.no_plan += SLOT_MINUTES;
      if (plan != Plan::ON && plan != Plan::OFF) continue;
      sum.compared += SLOT_MINUTES;
      if (off == (plan == Plan::OFF)) sum.matched += SLOT_MINUTES;
      else if (off) sum.unplanned += SLOT_MINUTES;
    }
    return sum;
  }
  Totals totals(int minute_now) const { return this->totals(this->today_, minute_now); }

  /** All stored days together; days that were never seen are left out. */
  Totals week(int minute_now) const {
    Totals sum;
    for (int back = 0; back < DAYS; ++back)
      if (this->find(this->today_ - back) != nullptr)
        sum.add(this->totals(this->today_ - back, back == 0 ? minute_now : DAY_MINUTES));
    return sum;
  }

  /**
   * Is it time to write to flash? Erasing flash costs the screen one frame,
   * so "power is still on" waits for the next quarter of an hour. An outage
   * and a changed schedule are written at once.
   */
  bool save_due(int minute) {
    const int quarter = minute / SAVE_MINUTES;
    if (this->unsaved_ == 0 || (!this->urgent_ && quarter == this->saved_quarter_)) return false;
    this->urgent_ = false;
    this->saved_quarter_ = quarter;
    return true;
  }

  /** One changed day to write to flash, or nullptr when all are saved. */
  const Day *next_unsaved() {
    for (int index = 0; index < DAYS; ++index)
      if (this->unsaved_ & (1 << index)) {
        this->unsaved_ &= ~(1 << index);
        return &this->days_[index];
      }
    return nullptr;
  }

 private:
  static int get_(const Steps &steps, int slot) {
    return (steps[slot / 4] >> (slot % 4 * 2)) & 3;
  }

  /** Which answer wins inside one step: nothing, a guess, on, off. */
  static int weight_(State state) {
    return state == State::OFF ? 3 : state == State::ON ? 2 : state == State::LIKELY_OFF ? 1 : 0;
  }

  bool record_span_(int64_t from, int64_t to, State state) {
    constexpr int STEP = SLOT_MINUTES * 60;
    bool changed = false;
    const int64_t oldest = static_cast<int64_t>(this->today_) * SLOTS - (DAYS - 1) * SLOTS;
    for (int64_t step = std::max(from / STEP, oldest); step <= to / STEP; ++step)
      changed |= this->record(static_cast<uint32_t>(step / SLOTS),
                              static_cast<int>(step % SLOTS) * SLOT_MINUTES, state);
    return changed;
  }

  void set_(Day &day, Steps &steps, int slot, int value) {
    uint8_t &cell = steps[slot / 4];
    const int shift = slot % 4 * 2;
    cell = static_cast<uint8_t>((cell & ~(3 << shift)) | (value << shift));
    this->unsaved_ |= 1 << (day.number % DAYS);
  }

  /** The day to write into; a day outside the last seven is refused. */
  Day *open_(uint32_t number) {
    if (number == 0 || number > this->today_ || number + DAYS <= this->today_) return nullptr;
    Day &day = this->days_[number % DAYS];
    if (day.number != number) {
      day = Day{};
      day.number = number;
      this->unsaved_ |= 1 << (number % DAYS);
    }
    return &day;
  }

  template <typename Timeline>
  static Plan promised_(const Timeline &timeline, int slot) {
    const int minute = slot * SLOT_MINUTES;
    for (size_t i = 0; i < timeline.count; ++i) {
      const auto &part = timeline.slots[i];
      if (minute < part.start_min || minute >= part.end_min) continue;
      if (part.type == 2) return Plan::OFF;
      if (part.type == 3) return Plan::POSSIBLE;
    }
    return Plan::ON;
  }

  std::array<Day, DAYS> days_{};
  uint32_t today_{0};
  uint8_t unsaved_{0};   // One bit per day.
  bool urgent_{false};
  int saved_quarter_{-1};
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
   * powered_at  - when power switched the meter on, 0 = it did not restart
   *               or restarted for another reason.
   * asked       - false while the meter has not said yet when it started; the
   *               question then stays open for the next reading.
   * Without an earlier reading the start of the cut is unknown, so nothing
   * is reported.
   */
  Cut observe(State state, uint32_t now, uint32_t known_until, uint32_t powered_at,
              bool asked = true) {
    if (this->last_on_ == 0) this->last_on_ = std::min(known_until, now);
    if (state != State::ON || !asked) return {};
    Cut cut;
    if (this->last_on_ != 0 && powered_at > this->last_on_ && powered_at <= now)
      cut = {this->last_on_, powered_at};
    this->last_on_ = now;
    return cut;
  }

  /** Time of the last reading with power, 0 = none. */
  uint32_t last_on() const { return this->last_on_; }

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

/** A mark before hours that contain an unconfirmed guess. */
inline const char *about(const Totals &sum) { return sum.likely > 0 ? "~" : ""; }

/** One line under the bars, for example "Факт: є 14:20 · нема 2:10". */
inline std::string summary(const Totals &totals, unsigned language) {
  static constexpr const char *const NONE[] = {
      "Факт: немає даних Shelly", "Факт: нет данных Shelly",
      "Actual: no Shelly data"};
  static constexpr const char *const FORMAT[] = {
      "Факт: є %d:%02d · нема %s%d:%02d · без даних %d:%02d",
      "Факт: есть %d:%02d · нет %s%d:%02d · без данных %d:%02d",
      "Actual: on %d:%02d · off %s%d:%02d · no data %d:%02d"};
  const unsigned lang = language < 3 ? language : 0;
  if (totals.on + totals.off == 0) return NONE[lang];
  char text[112];
  std::snprintf(text, sizeof(text), FORMAT[lang], totals.on / 60,
                totals.on % 60, about(totals), totals.off / 60, totals.off % 60,
                totals.unknown / 60, totals.unknown % 60);
  return text;
}

/** Short names at the right end of the two bars. */
inline const char *bar_name(bool actual, unsigned language) {
  static constexpr const char *const NAMES[2][3] = {
      {"План", "План", "Plan"}, {"Факт", "Факт", "Real"}};
  return NAMES[actual ? 1 : 0][language < 3 ? language : 0];
}

/** Local calendar date of a day number, for example "24.12". */
inline std::string date_text(uint32_t number) {
  // The same March-based calendar as in day_number, run backwards.
  const int days = static_cast<int>(number) + 719468;
  const int in_era = days % 146097;
  const int year = (in_era - in_era / 1460 + in_era / 36524 - in_era / 146096) / 365;
  const int in_year = in_era - (365 * year + year / 4 - year / 100);
  const int from_march = (5 * in_year + 2) / 153;
  char text[16];
  std::snprintf(text, sizeof(text), "%02d.%02d", in_year - (153 * from_march + 2) / 5 + 1,
                from_march < 10 ? from_march + 3 : from_march - 9);
  return text;
}

/** How well the schedule came true, or that there was none to compare. */
inline std::string match(const Totals &sum, unsigned lang) {
  static constexpr const char *const NONE[] = {"без графіка", "без графика", "no schedule"};
  static constexpr const char *const FORMAT[] = {
      "збіг %d %%", "совпало %d %%", "match %d %%"};
  if (sum.compared == 0) return NONE[lang];
  char text[40];
  std::snprintf(text, sizeof(text), FORMAT[lang], sum.matched * 100 / sum.compared);
  return text;
}

/** End of a statistics row, for example "нет 2:10 · совпало 92 %". */
inline std::string day_line(const Totals &sum, unsigned language) {
  static constexpr const char *const NONE[] = {"немає даних", "нет данных", "no data"};
  static constexpr const char *const FORMAT[] = {
      "нема %s%d:%02d · ", "нет %s%d:%02d · ", "off %s%d:%02d · "};
  const unsigned lang = language < 3 ? language : 0;
  if (sum.on + sum.off == 0) return NONE[lang];
  char text[40];
  std::snprintf(text, sizeof(text), FORMAT[lang], about(sum), sum.off / 60, sum.off % 60);
  return text + match(sum, lang);
}

/** The line under the rows: all days together. */
inline std::string week_line(const Totals &sum, unsigned language) {
  static constexpr const char *const FORMAT[] = {
      "Разом: без світла %s%d:%02d · поза графіком %d:%02d · без графіка %d:%02d · без даних %d:%02d · ",
      "Всего: без света %s%d:%02d · вне графика %d:%02d · без графика %d:%02d · без данных %d:%02d · ",
      "Total: off %s%d:%02d · unplanned %d:%02d · no schedule %d:%02d · no data %d:%02d · "};
  const unsigned lang = language < 3 ? language : 0;
  char text[200];
  std::snprintf(text, sizeof(text), FORMAT[lang], about(sum), sum.off / 60, sum.off % 60,
                sum.unplanned / 60, sum.unplanned % 60,
                sum.no_plan / 60, sum.no_plan % 60, sum.unknown / 60, sum.unknown % 60);
  return text + match(sum, lang);
}

enum class Label { OPEN, CLOSE, TITLE };

/** Fixed texts of the statistics view. */
inline const char *label(Label item, unsigned language) {
  static constexpr const char *const TEXT[3][3] = {
      {"Статистика", "Статистика", "Statistics"},
      {"Графік", "График", "Schedule"},
      {"7 днів: зверху план, знизу факт", "7 дней: сверху план, снизу факт",
       "7 days: plan above, actual below"}};
  return TEXT[static_cast<int>(item)][language < 3 ? language : 0];
}

}  // namespace usp_power_fact
