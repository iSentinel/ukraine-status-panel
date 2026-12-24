#include "refresh_health_stage.h"

#include <cassert>
#include <cstdint>
#include <iostream>
#include <limits>

using usp_lcd_stage::RefreshHealthCounters;
using esphome::lvgl::RefreshProfile;
using esphome::lvgl::RefreshProfileSample;

void test_no_draw_and_slow_handler() {
  RefreshHealthCounters counters(50);
  RefreshProfile profile;
  profile.begin(20);
  auto empty = profile.end(26);
  counters.observe(empty);
  profile.begin(100);
  auto slow = profile.end(170);
  counters.observe(slow);
  const auto count = counters.current();
  assert(count.handlers == 2 && count.attempted_renders == 0);
  assert(count.completed_renders == 0 && count.missing_ready == 0);
  assert(count.slow_handlers == 1 && count.max_handler_ms == 70);
}

void test_complete_missing_and_invalid() {
  RefreshHealthCounters counters(25);
  RefreshProfile profile;
  profile.begin(10);
  profile.render_start(12);
  profile.ready(19);
  counters.observe(profile.end(23));
  profile.begin(100);
  profile.render_start(110);
  counters.observe(profile.end(145));
  RefreshProfileSample invalid{};
  invalid.ready_seen = true;
  counters.observe(invalid);
  const auto count = counters.current();
  assert(count.handlers == 3 && count.attempted_renders == 2);
  assert(count.completed_renders == 1 && count.missing_ready == 1);
  assert(count.invalid_samples == 1 && count.slow_handlers == 1);
}

void test_rollover_without_false_missing() {
  RefreshHealthCounters counters;
  RefreshProfile profile;
  profile.begin(UINT32_MAX - 6);
  profile.render_start(UINT32_MAX - 4);
  profile.ready(2);
  counters.observe(profile.end(4));
  const auto count = counters.current();
  assert(count.handlers == 1 && count.completed_renders == 1);
  assert(count.missing_ready == 0 && count.max_handler_ms == 11);
}

void test_high_volume_counter_and_snapshot() {
  RefreshHealthCounters counters(100);
  RefreshProfileSample sample{};
  sample.handler_ms = 3;
  sample.render_seen = sample.ready_seen = true;
  for (uint32_t i = 0; i < 100000; ++i) counters.observe(sample);
  auto copy = counters.current();
  assert(copy.handlers == 100000 && copy.completed_renders == 100000);
  sample.handler_ms = 200;
  sample.ready_seen = false;
  counters.observe(sample);
  assert(copy.missing_ready == 0);
  assert(counters.current().missing_ready == 1);
  assert(counters.current().max_handler_ms == 200);
}

int main() {
  test_no_draw_and_slow_handler();
  test_complete_missing_and_invalid();
  test_rollover_without_false_missing();
  test_high_volume_counter_and_snapshot();
  std::cout << "LCD_REFRESH_HEALTH_STAGE=PASS future_only_no_hardware\n";
}
