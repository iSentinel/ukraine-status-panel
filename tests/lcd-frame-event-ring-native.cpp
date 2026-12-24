#include "lcd_frame_event_ring.h"

#include <cassert>
#include <cstdint>
#include <iostream>
#include <limits>

using usp_lcd_future::EventKind;
using usp_lcd_future::FrameEventRing;

void test_starts_empty() {
  FrameEventRing ring;
  FrameEventRing::Items rows{};
  assert(ring.copy_chronological(rows) == 0);
  assert(ring.lost_events() == 0 && ring.complete_capture());
  assert(sizeof(FrameEventRing) <= 1200);
}

void test_ordered_three_events() {
  FrameEventRing ring;
  FrameEventRing::Items rows{};
  assert(ring.push(1, 200, EventKind::SUBMIT));
  assert(ring.push(1, 201, EventKind::HARDWARE_COMPLETE));
  assert(ring.push(1, 202, EventKind::LVGL_READY));
  assert(ring.copy_chronological(rows) == 3);
  assert(rows[0].sequence == 0 && rows[2].sequence == 2);
  assert(rows[0].kind == EventKind::SUBMIT);
  assert(rows[1].kind == EventKind::HARDWARE_COMPLETE);
  assert(rows[2].kind == EventKind::LVGL_READY);
  assert(ring.complete_capture());
}

void test_bounded_overflow_is_visible() {
  FrameEventRing ring;
  FrameEventRing::Items rows{};
  for (uint32_t i = 1; i <= 100; ++i)
    assert(ring.push(i, i * 2, EventKind::SUBMIT));
  assert(ring.size() == FrameEventRing::CAPACITY);
  assert(ring.lost_events() == 36);
  assert(!ring.complete_capture());  // Overflow is not full evidence.
  assert(ring.copy_chronological(rows) == FrameEventRing::CAPACITY);
  assert(rows.front().frame_id == 37);
  assert(rows.back().frame_id == 100);
  assert(rows.front().sequence == 36);
}

void test_millis_rollover_is_preserved() {
  FrameEventRing ring;
  FrameEventRing::Items rows{};
  const uint32_t before = std::numeric_limits<uint32_t>::max() - 2U;
  assert(ring.push(3, before, EventKind::SUBMIT));
  assert(ring.push(3, 1, EventKind::HARDWARE_COMPLETE));
  assert(ring.copy_chronological(rows) == 2);
  assert(rows[0].tick_ms == before && rows[1].tick_ms == 1);
  assert(rows[0].sequence + 1 == rows[1].sequence);
}

void test_invalid_event_keeps_snapshot() {
  FrameEventRing ring;
  FrameEventRing::Items rows{};
  assert(!ring.push(0, 20, EventKind::SUBMIT));
  assert(!ring.push(1, 20, static_cast<EventKind>(90)));
  assert(ring.copy_chronological(rows) == 0);
  assert(ring.lost_events() == 0);
}

void test_single_owner_repeated_snapshot() {
  FrameEventRing ring;
  FrameEventRing::Items rows{};
  for (uint32_t i = 1; i <= 64; ++i)
    assert(ring.push(i, 15, EventKind::LVGL_READY));
  assert(ring.copy_chronological(rows) == 64);
  assert(rows[0].frame_id == 1);
  assert(ring.copy_chronological(rows) == 64);
  assert(rows[63].frame_id == 64);
  assert(ring.push(65, 17, EventKind::RGB_RESTART));
  assert(!ring.complete_capture() && ring.lost_events() == 1);
}

int main() {
  test_starts_empty();
  test_ordered_three_events();
  test_bounded_overflow_is_visible();
  test_millis_rollover_is_preserved();
  test_invalid_event_keeps_snapshot();
  test_single_owner_repeated_snapshot();
  std::cout << "LCD_FRAME_RING=PASS cases=6 single_owner_no_runtime\n";
}
