#include "pro3em_freshness.h"

#include <cassert>
#include <cstdint>
#include <iostream>

using esphome::usp_shelly_pro3em_edge::sample_is_fresh;
using esphome::usp_shelly_pro3em_edge::should_notify_ui;

struct Display {
  bool was_fresh{false};
  int events{0};

  void observe(bool pending, bool current) {
    if (should_notify_ui(pending, was_fresh, current)) ++events;
    was_fresh = current;
  }
};

int main() {
  Display display;
  display.observe(false, false);
  assert(display.events == 0);
  display.observe(true, sample_is_fresh(1000, 1000, 20000, true));
  assert(display.events == 1);
  display.observe(false, sample_is_fresh(1500, 1000, 20000, true));
  assert(display.events == 1);
  display.observe(false, sample_is_fresh(1501, 1000, 20000, false));
  assert(display.events == 2);
  display.observe(false, sample_is_fresh(1502, 1000, 20000, false));
  assert(display.events == 2);
  display.observe(true, sample_is_fresh(1600, 1600, 20000, true));
  assert(display.events == 3);
  display.observe(false, sample_is_fresh(21601, 1600, 20000, true));
  assert(display.events == 4);
  display.observe(false, sample_is_fresh(22000, 1600, 20000, true));
  assert(display.events == 4);
  display.observe(true, false);
  assert(display.events == 5);
  assert(sample_is_fresh(99, UINT32_MAX - 10, 110, true));
  std::cout << "PRO3EM_EDGE_NATIVE=PASS states=9 events=5 "
               "disconnect_immediate=1 no_repeat=1 expiry_once=1\n";
}
