#pragma once

#include "usp_clock_presentation.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace usp_alarm_schedule {

constexpr size_t SLOT_COUNT = 3;
constexpr uint32_t STORE_MAGIC = 0x55414C4D;
constexpr uint16_t STORE_VERSION = 1;
/** An alarm missed by at most this many minutes still rings. */
constexpr unsigned CATCH_UP_MINUTES = 10;
constexpr unsigned SNOOZE_MINUTES = 10;
/** The sound stops by itself after this time; the window stays open. */
constexpr unsigned RING_MINUTES = 10;

/** One civil-time schedule; Sunday is bit zero, matching ESPHome weekday. */
struct Record {
  uint16_t minute{420};
  uint8_t weekdays{127};
  uint8_t enabled{0};
  uint32_t fired_day{0};
};

struct Store {
  uint32_t magic{STORE_MAGIC};
  uint16_t version{STORE_VERSION};
  uint16_t reserved{0};
  std::array<Record, SLOT_COUNT> slots{};
};

static_assert(sizeof(Record) == 8, "Alarm record layout changed");
static_assert(sizeof(Store) == 32, "Alarm storage must stay bounded");

/** The UTC minute detects corrections; the civil day prevents DST repeats. */
struct Clock {
  usp_clock::Calendar local{};
  uint32_t epoch{};
};

inline uint32_t day_key(const usp_clock::Calendar &value) {
  return value.year * 10000U + value.month * 100U + value.day;
}

/** Return the next civil date key without assuming YYYYMMDD + 1 is valid. */
inline uint32_t next_day_key(usp_clock::Calendar value) {
  constexpr uint8_t days[] = {31, 28, 31, 30, 31, 30,
                              31, 31, 30, 31, 30, 31};
  const bool leap = value.year % 4 == 0 &&
      (value.year % 100 != 0 || value.year % 400 == 0);
  const unsigned maximum = days[value.month - 1] +
      (value.month == 2 && leap ? 1 : 0);
  if (value.day < maximum) {
    ++value.day;
  } else {
    value.day = 1;
    if (value.month < 12) ++value.month;
    else { value.month = 1; ++value.year; }
  }
  return day_key(value);
}

/** Keep one-day rollback dedup.
 * Ignore implausibly future persisted firing days.
 */
inline bool firing_guard_active(uint32_t fired_day,
                                const usp_clock::Calendar &local) {
  const uint32_t today = day_key(local);
  if (fired_day < today) return false;
  if (fired_day == today) return true;
  return fired_day <= next_day_key(local);
}

/** Accept only an exact, unambiguous 24-hour HH:MM value. */
inline bool parse_time(const char *text, uint16_t *minute) {
  if (text == nullptr || minute == nullptr || std::strlen(text) != 5 ||
      text[2] != ':' || text[0] < '0' || text[0] > '9' ||
      text[1] < '0' || text[1] > '9' || text[3] < '0' ||
      text[3] > '9' || text[4] < '0' || text[4] > '9') return false;
  const unsigned hours = (text[0] - '0') * 10 + text[1] - '0';
  const unsigned minutes = (text[3] - '0') * 10 + text[4] - '0';
  if (hours > 23 || minutes > 59) return false;
  *minute = hours * 60 + minutes;
  return true;
}

inline bool valid_day(uint32_t value) {
  if (value == 0) return true;
  if (value < 20190101U || value > 20991231U) return false;
  const usp_clock::Calendar calendar{
      static_cast<uint16_t>(value / 10000),
      static_cast<uint8_t>(value / 100 % 100),
      static_cast<uint8_t>(value % 100), 0, 0, 1, true};
  return usp_clock::valid(calendar);
}

inline bool valid(const Record &record) {
  return record.minute < 1440 && record.weekdays > 0 &&
      record.weekdays <= 127 && record.enabled <= 1 &&
      valid_day(record.fired_day);
}

/** Detect only the one-hour civil jump used by spring DST.
 * UTC continuity is checked separately by look_back().
 */
inline bool spring_forward_gap(const usp_clock::Calendar &previous,
                               const usp_clock::Calendar &current) {
  if (previous.year != current.year || previous.month != current.month ||
      previous.day != current.day || previous.weekday != current.weekday) {
    return false;
  }
  const unsigned before = previous.hour * 60U + previous.minute;
  const unsigned now = current.hour * 60U + current.minute;
  return now == before + 61U;
}

/** How many local minutes to check, counting back from the current one.
 * Normally only the current minute. After a restart, a stall or a clock
 * correction the last CATCH_UP_MINUTES are checked too, so a short power cut
 * at 07:00 does not lose the 07:00 alarm. The spring clock change adds its
 * skipped hour. Zero means the clock did not move forward.
 */
inline unsigned look_back(bool armed, int64_t delta,
                          const usp_clock::Calendar &previous,
                          const usp_clock::Calendar &current) {
  if (!armed || delta > CATCH_UP_MINUTES) return CATCH_UP_MINUTES;
  if (delta < 1) return 0;
  const unsigned window = static_cast<unsigned>(delta);
  return delta == 1 && spring_forward_gap(previous, current) ? window + 60U
                                                             : window;
}

/** No heap allocation, network work, sound output or flash writes in this core. */
class Schedule {
 public:
  const Store &store() const { return store_; }
  const Record *slot(size_t index) const {
    return index < SLOT_COUNT ? &store_.slots[index] : nullptr;
  }
  uint8_t active() const { return active_; }
  uint16_t active_minute(size_t index) const { return active_minutes_[index]; }
  void dismiss() { active_ = 0; snoozed_ = 0; }
  uint8_t snoozed() const { return snoozed_; }

  /** Close the window now and ring again later. Lost after a restart. */
  void snooze() {
    if (!active_) return;
    snoozed_ |= active_;
    active_ = 0;
    snooze_until_ = last_utc_minute_ + SNOOZE_MINUTES;
  }

  /** The window may stay open for hours, the sound may not. */
  bool ringing() const {
    return active_ && last_utc_minute_ - rang_at_ < RING_MINUTES;
  }

  /** Corrupt or unsupported storage leaves all default schedules disabled. */
  bool restore(const Store &value) {
    if (value.magic != STORE_MAGIC || value.version != STORE_VERSION ||
        value.reserved != 0) return false;
    for (const auto &record : value.slots)
      if (!valid(record)) return false;
    store_ = value;
    armed_ = false;
    dismiss();
    return true;
  }

  /** Preserve the firing guard when a user edits or toggles a schedule. */
  bool configure(size_t index, uint16_t minute, uint8_t days, bool enabled) {
    if (index >= SLOT_COUNT) return false;
    const Record next{minute, days, static_cast<uint8_t>(enabled),
                      store_.slots[index].fired_day};
    if (!valid(next)) return false;
    store_.slots[index] = next;
    if (!enabled) {
      active_ &= static_cast<uint8_t>(~(1U << index));
      snoozed_ &= static_cast<uint8_t>(~(1U << index));
    }
    return true;
  }

  /** Return the alarms that start ringing now; each rings once a day. */
  uint8_t poll(const Clock &clock) {
    if (!usp_clock::valid(clock.local) || clock.epoch < 1546300800U) {
      armed_ = false;
      return 0;
    }
    const uint32_t utc_minute = clock.epoch / 60;
    const int64_t delta = int64_t(utc_minute) - last_utc_minute_;
    const auto previous_local = last_local_;
    last_utc_minute_ = utc_minute;
    last_local_ = clock.local;
    const unsigned window =
        look_back(armed_, delta, previous_local, clock.local);
    armed_ = true;
    if (window == 0) return 0;
    const unsigned current_minute =
        clock.local.hour * 60U + clock.local.minute;
    uint8_t due = take_snoozed_();
    const uint32_t day = day_key(clock.local);
    for (size_t index = 0; index < SLOT_COUNT; ++index) {
      auto &record = store_.slots[index];
      const bool already_fired =
          firing_guard_active(record.fired_day, clock.local);
      const bool weekday_due =
          record.weekdays & (1U << (clock.local.weekday - 1));
      // Only within one day: 23:58 is not repeated after midnight.
      const bool minute_due = record.minute <= current_minute &&
                              current_minute - record.minute < window;
      if (!record.enabled || already_fired || !weekday_due || !minute_due) {
        continue;
      }
      record.fired_day = day;
      active_minutes_[index] = record.minute;
      due |= 1U << index;
    }
    active_ |= due;
    if (due) rang_at_ = last_utc_minute_;
    return due;
  }

 private:
  /** Give back the snoozed alarms once their time has come. */
  uint8_t take_snoozed_() {
    if (!snoozed_ || last_utc_minute_ < snooze_until_) return 0;
    const uint8_t due = snoozed_;
    snoozed_ = 0;
    return due;
  }

  Store store_{};
  uint32_t last_utc_minute_{};
  usp_clock::Calendar last_local_{};
  bool armed_{false};
  uint8_t active_{};
  uint8_t snoozed_{};
  uint32_t snooze_until_{};
  uint32_t rang_at_{};
  std::array<uint16_t, SLOT_COUNT> active_minutes_{};
};

}  // namespace usp_alarm_schedule
