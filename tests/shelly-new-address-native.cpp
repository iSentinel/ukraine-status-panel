// Checks of the rules for finding the meter at a new address.
#include "meter_finder.h"

#include <cassert>

using namespace esphome::usp_shelly_pro3em_edge;

/** Only the name of a Pro 3EM may be looked up in the network. */
void names() {
  assert(meter_name_valid("shellypro3em-0123456789ab"));
  for (const char *bad : {"", "shellypro3em-", "shellypro3em-0123456789a",
                          "shellypro3em-0123456789abc", "shellypro3em-0123456789AB",
                          "shellypro3em-0123456789a.", "shellyplus1x-0123456789ab"})
    assert(!meter_name_valid(bad));
}

/** The first search comes after a minute of silence, then one a minute. */
void once_a_minute() {
  MeterFinder finder;
  assert(!finder.due(true, false, 1000));
  assert(!finder.due(true, false, 60999));
  assert(finder.due(true, false, 61000));
  assert(!finder.due(true, false, 73000));
  assert(finder.due(true, false, 121000));
}

/** An answer or a lost Wi-Fi starts the minute again. */
void starts_again() {
  MeterFinder finder;
  finder.due(true, false, 0);
  assert(!finder.due(true, true, 59000));
  assert(!finder.due(true, false, 61000));
  assert(!finder.due(false, false, 120000));
  assert(!finder.due(true, false, 121500));
  assert(finder.due(true, false, 181500));
}

/** The millisecond counter starts over after 49 days. */
void counter_wraps() {
  MeterFinder finder;
  const uint32_t start = 0xFFFFFFFFu - 1000u;
  finder.due(true, false, start);
  assert(!finder.due(true, false, start + 59000u));
  assert(finder.due(true, false, start + 60000u));
}

int main() {
  names();
  once_a_minute();
  starts_again();
  counter_wraps();
}
