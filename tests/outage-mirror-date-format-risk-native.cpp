#include "outage_calendar.h"

#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>

using esphome::usp_outage::CalendarDate;
using esphome::usp_outage::valid_calendar_date;

bool proposed_format(CalendarDate day, std::string *result) {
  if (result == nullptr || !valid_calendar_date(day)) return false;
  char buffer[16];
  const int written = std::snprintf(buffer, sizeof(buffer), "%04u-%02u-%02u",
                                    unsigned(day.year), unsigned(day.month),
                                    unsigned(day.day));
  if (written != 10) return false;
  *result = buffer;
  return true;
}

int main() {
  std::string date;
  assert(proposed_format({2026, 11, 19}, &date));
  assert(date == "2026-11-19");
  assert(proposed_format({2024, 2, 29}, &date));
  assert(date == "2024-02-29");
  assert(proposed_format({9999, 12, 31}, &date));
  assert(date == "9999-12-31");
  assert(!proposed_format({10000, 12, 31}, &date));
  assert(!proposed_format({2025, 2, 29}, &date));
  assert(!proposed_format({2026, 13, 31}, &date));
  assert(!proposed_format({2026, 11, 0}, &date));
  assert(!proposed_format({2026, 11, 19}, nullptr));
  char legacy[11];
  const int required = std::snprintf(
      legacy, sizeof(legacy), "%04u-%02u-%02u",
      10000U, 12U, 31U);
  assert(required == 11);
  assert(std::strlen(legacy) == 10);
  assert(std::string(legacy) == "10000-12-3");
  std::puts("OUTAGE_MIRROR_DATE_RISK=REPRODUCED "
            "legacy_year10000_truncation=1 guarded_calendar_cases=8");
}
