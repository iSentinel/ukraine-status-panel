#include "alarm_schedule.h"
#include <cassert>
#include <cstdio>
#include <cstring>

using usp_alarm_schedule::Clock;
using usp_alarm_schedule::Schedule;

static Clock clock_at(unsigned day, unsigned hour, unsigned minute,
                      uint32_t epoch, unsigned weekday = 4) {
  return {{2026, 10, static_cast<uint8_t>(day), static_cast<uint8_t>(hour),
           static_cast<uint8_t>(minute), static_cast<uint8_t>(weekday), true},
          epoch};
}

static Clock kyiv_spring_clock(unsigned hour, unsigned minute,
                               uint32_t epoch) {
  return {{2026, 3, 29, static_cast<uint8_t>(hour),
           static_cast<uint8_t>(minute), 7, true}, epoch};
}

static void parsing_and_storage() {
  uint16_t minutes = 99;
  assert(usp_alarm_schedule::parse_time("00:00", &minutes) && minutes == 0);
  assert(usp_alarm_schedule::parse_time("23:59", &minutes) && minutes == 1439);
  for (const char *bad : {"24:00", "23:60", "7:00", " 07:00", "07:00 ",
                          "07x00", "-1:00", "07:0a", "", "07:00:00"})
    assert(!usp_alarm_schedule::parse_time(bad, &minutes));
  assert(!usp_alarm_schedule::parse_time(nullptr, &minutes));
  assert(!usp_alarm_schedule::parse_time("07:00", nullptr));
  Schedule schedule;
  assert(schedule.active() == 0);
  for (size_t index = 0; index < 3; ++index)
    assert(!schedule.slot(index)->enabled);
  assert(!schedule.configure(3, 420, 127, true));
  assert(!schedule.configure(0, 1440, 127, true));
  assert(!schedule.configure(0, 420, 0, true));
  assert(!schedule.configure(0, 420, 128, true));
  assert(schedule.slot(3) == nullptr);
  assert(!usp_alarm_schedule::valid_day(675550101));
  auto saved = schedule.store();
  saved.slots[0].enabled = 2;
  assert(!schedule.restore(saved));
  saved = schedule.store();
  saved.slots[0].fired_day = 20260230;
  assert(!schedule.restore(saved));
  saved = schedule.store();
  saved.version = 999;
  assert(!schedule.restore(saved));
  assert(!schedule.slot(0)->enabled);
}

static void normal_and_persistent_dedup() {
  Schedule schedule;
  assert(schedule.configure(0, 420, 127, true));
  assert(schedule.configure(1, 420, 127, true));
  assert(schedule.poll(clock_at(21, 6, 59, 1792555140)) == 0);
  assert(schedule.poll(clock_at(21, 7, 0, 1792555200)) == 3);
  assert(schedule.poll(clock_at(21, 7, 0, 1792555210)) == 0);
  assert(schedule.active() == 3);
  assert(schedule.configure(0, 500, 127, true));
  assert(schedule.active_minute(0) == 420);
  assert(schedule.slot(0)->minute == 500);
  assert(schedule.configure(0, 420, 127, true));
  schedule.dismiss();
  assert(schedule.active() == 0);
  const auto saved = schedule.store();
  Schedule rebooted;
  assert(rebooted.restore(saved));
  assert(rebooted.poll(clock_at(21, 6, 59, 1792558740)) == 0);
  assert(rebooted.poll(clock_at(21, 7, 0, 1792558800)) == 0);
  assert(rebooted.configure(0, 421, 127, true));
  assert(rebooted.poll(clock_at(21, 7, 1, 1792558860)) == 0);
  assert(rebooted.poll(clock_at(22, 6, 59, 1792641540)) == 0);
  assert(rebooted.poll(clock_at(22, 7, 0, 1792641600)) == 2);
  assert(rebooted.poll(clock_at(22, 7, 1, 1792641660)) == 1);
}

static void weekdays_trust_and_jumps() {
  Schedule schedule;
  assert(schedule.configure(0, 420, 62, true));
  assert(schedule.poll(clock_at(24, 6, 59, 1792814340, 7)) == 0);
  assert(schedule.poll(clock_at(24, 7, 0, 1792814400, 7)) == 0);
  assert(schedule.configure(1, 420, 65, true));
  assert(schedule.poll(clock_at(25, 6, 59, 1792900740, 1)) == 0);
  assert(schedule.poll(clock_at(25, 7, 0, 1792900800, 1)) == 2);
  auto invalid = clock_at(26, 6, 59, 1792987140, 2);
  invalid.local.trusted = false;
  assert(schedule.poll(invalid) == 0);
  // The clock is trusted again at 07:00 sharp: the alarm must not be lost.
  assert(schedule.poll(clock_at(26, 7, 0, 1792987200, 2)) == 1);
  assert(schedule.poll(clock_at(27, 6, 59, 1793073540, 3)) == 0);
  assert(schedule.poll(clock_at(27, 7, 0, 1793073600, 3)) == 1);
  assert(schedule.configure(2, 421, 127, true));
  assert(schedule.poll(clock_at(27, 7, 1, 1793077200, 3)) == 4);
  assert(schedule.poll(clock_at(27, 7, 2, 1793073660, 3)) == 0);
  assert(schedule.poll(clock_at(27, 7, 3, 1793073720, 3)) == 0);
}

static void future_fired_day_is_bounded() {
  Schedule schedule;
  assert(schedule.configure(0, 420, 127, true));
  auto saved = schedule.store();
  saved.slots[0].fired_day = 20261130;
  assert(schedule.restore(saved));
  assert(schedule.poll(clock_at(22, 6, 59, 1792645140, 5)) == 0);
  assert(schedule.poll(clock_at(22, 7, 0, 1792645200, 5)) == 1);
  assert(schedule.slot(0)->fired_day == 20261022);

  Schedule rollback_guard;
  saved.slots[0].fired_day = 20261023;
  assert(rollback_guard.restore(saved));
  assert(rollback_guard.poll(clock_at(22, 6, 59, 1792645140, 5)) == 0);
  assert(rollback_guard.poll(clock_at(22, 7, 0, 1792645200, 5)) == 0);

  usp_clock::Calendar month_end{2026, 10, 31, 7, 0, 7, true};
  assert(usp_alarm_schedule::next_day_key(month_end) == 20261101);
  month_end = {2028, 2, 29, 7, 0, 3, true};
  assert(usp_alarm_schedule::next_day_key(month_end) == 20280301);
}

static void repeated_dst_civil_minute() {
  Schedule schedule;
  assert(schedule.configure(0, 210, 127, true));
  assert(schedule.poll(clock_at(25, 3, 29, 1792895340, 1)) == 0);
  assert(schedule.poll(clock_at(25, 3, 30, 1792895400, 1)) == 1);
  assert(schedule.poll(clock_at(25, 3, 29, 1792898940, 1)) == 0);
  assert(schedule.poll(clock_at(25, 3, 30, 1792899000, 1)) == 0);
  assert(schedule.slot(0)->fired_day == 20261025);
}

static void spring_forward_skipped_hour() {
  Schedule schedule;
  assert(schedule.configure(0, 180, 127, true));
  assert(schedule.configure(1, 210, 127, true));
  assert(schedule.configure(2, 239, 127, true));
  assert(schedule.poll(kyiv_spring_clock(2, 59, 1774745940)) == 0);
  assert(schedule.poll(kyiv_spring_clock(4, 0, 1774746000)) == 7);
  assert(schedule.active_minute(0) == 180);
  assert(schedule.active_minute(1) == 210);
  assert(schedule.active_minute(2) == 239);
  for (size_t index = 0; index < 3; ++index)
    assert(schedule.slot(index)->fired_day == 20260329);
}

static void spring_forward_is_not_generic_catchup() {
  Schedule local_jump;
  assert(local_jump.configure(0, 210, 127, true));
  assert(local_jump.poll(kyiv_spring_clock(2, 59, 1774745940)) == 0);
  assert(local_jump.poll(kyiv_spring_clock(5, 0, 1774746000)) == 0);

  Schedule utc_jump;
  assert(utc_jump.configure(0, 210, 127, true));
  assert(utc_jump.poll(kyiv_spring_clock(2, 59, 1774745940)) == 0);
  assert(utc_jump.poll(kyiv_spring_clock(4, 0, 1774749540)) == 0);

  Schedule boot;
  assert(boot.configure(0, 210, 127, true));
  assert(boot.poll(kyiv_spring_clock(4, 0, 1774746000)) == 0);

  Schedule exact_after_gap;
  assert(exact_after_gap.configure(0, 240, 127, true));
  assert(exact_after_gap.poll(kyiv_spring_clock(2, 59, 1774745940)) == 0);
  assert(exact_after_gap.poll(kyiv_spring_clock(4, 0, 1774746000)) == 1);
}

/** A restart or a stall of a few minutes must not lose the alarm. */
static void short_gap_is_caught_up() {
  for (unsigned late = 0; late < 15; ++late) {
    Schedule boot;
    assert(boot.configure(0, 420, 127, true));
    const auto now = clock_at(21, 7, late, 1792555200 + late * 60);
    assert(boot.poll(now) == (late < 10 ? 1 : 0));
    assert(boot.poll(now) == 0);
    Schedule stalled;
    assert(stalled.configure(0, 420, 127, true));
    assert(stalled.poll(clock_at(21, 6, 59, 1792555140)) == 0);
    assert(stalled.poll(now) == (late < 10 ? 1 : 0));
  }
  Schedule midnight;
  assert(midnight.configure(0, 1438, 127, true));
  assert(midnight.poll(clock_at(22, 0, 2, 1792616520, 5)) == 0);
  // Setting a time that has just passed does not ring while running.
  Schedule edited;
  assert(edited.poll(clock_at(21, 7, 3, 1792555380)) == 0);
  assert(edited.configure(0, 420, 127, true));
  assert(edited.poll(clock_at(21, 7, 4, 1792555440)) == 0);
}

/** Snooze rings once more; closing or switching off cancels it. */
static void snooze_and_ring_limit() {
  const uint32_t seven = 1792555200;
  Schedule schedule;
  assert(!schedule.ringing());
  assert(schedule.configure(0, 420, 127, true));
  assert(schedule.poll(clock_at(21, 7, 0, seven)) == 1 && schedule.ringing());
  schedule.snooze();
  assert(!schedule.active() && !schedule.ringing() && schedule.snoozed() == 1);
  for (unsigned minute = 1; minute < 10; ++minute)
    assert(schedule.poll(clock_at(21, 7, minute, seven + minute * 60)) == 0);
  assert(schedule.poll(clock_at(21, 7, 10, seven + 600)) == 1);
  assert(schedule.active() == 1 && schedule.active_minute(0) == 420);
  for (unsigned minute = 11; minute < 20; ++minute) {
    assert(schedule.poll(clock_at(21, 7, minute, seven + minute * 60)) == 0);
    assert(schedule.ringing());
  }
  assert(schedule.poll(clock_at(21, 7, 20, seven + 1200)) == 0);
  assert(!schedule.ringing() && schedule.active() == 1);
  schedule.snooze();
  schedule.dismiss();
  assert(schedule.snoozed() == 0);
  assert(schedule.poll(clock_at(21, 7, 30, seven + 1800)) == 0);
  Schedule off;
  assert(off.configure(1, 420, 127, true));
  assert(off.poll(clock_at(21, 7, 0, seven)) == 2);
  off.snooze();
  assert(off.configure(1, 420, 127, false) && off.snoozed() == 0);
}

int main() {
  parsing_and_storage();
  normal_and_persistent_dedup();
  weekdays_trust_and_jumps();
  future_fired_day_is_bounded();
  repeated_dst_civil_minute();
  spring_forward_skipped_hour();
  spring_forward_is_not_generic_catchup();
  short_gap_is_caught_up();
  snooze_and_ring_limit();
  std::puts("ALARM_SCHEDULE=PASS bounded32B disabled_defaults parse weekdays "
            "catchup_10min snooze ring_limit multi_alarm edit_guard future_guard "
            "DST spring_forward reboot_dedup");
}
