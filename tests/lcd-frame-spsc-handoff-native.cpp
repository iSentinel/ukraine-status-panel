#include "lcd_frame_spsc_handoff.h"

#include <atomic>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <limits>
#include <thread>

using usp_lcd_future::EventKind;
using usp_lcd_future::FrameEvent;
using usp_lcd_future::FrameEventSpsc;

void empty_and_invalid() {
  FrameEventSpsc queue;
  FrameEvent row{};
  assert(!queue.pop(row));
  assert(!queue.push(FrameEvent{1, 0, 1, EventKind::SUBMIT}));
  assert(!queue.push(FrameEvent{
      2, 1, 2, static_cast<EventKind>(70)}));
  assert(queue.dropped_events() == 0 && queue.complete_capture());
}

void ordered_delivery() {
  FrameEventSpsc queue;
  FrameEvent row{};
  for (uint32_t i = 1; i <= 40; ++i)
    assert(queue.push(FrameEvent{i, i, i * 5, EventKind::SUBMIT}));
  assert(queue.pending() == 40);
  for (uint32_t i = 1; i <= 40; ++i) {
    assert(queue.pop(row) && row.frame_id == i && row.sequence == i);
  }
  assert(!queue.pop(row) && queue.complete_capture());
}

void overflow_is_permanent() {
  FrameEventSpsc queue;
  FrameEvent row{};
  for (uint32_t i = 1; i <= 64; ++i)
    assert(queue.push(FrameEvent{i, i, i, EventKind::SUBMIT}));
  assert(!queue.push(FrameEvent{65, 65, 65, EventKind::SUBMIT}));
  assert(queue.dropped_events() == 1 && !queue.complete_capture());
  for (uint32_t i = 1; i <= 64; ++i) {
    assert(queue.pop(row) && row.frame_id == i);
  }
  assert(!queue.pop(row) && !queue.complete_capture());
}

void tick_wrap_preserved() {
  FrameEventSpsc queue;
  FrameEvent row{};
  auto almost = std::numeric_limits<uint32_t>::max() - 1;
  assert(queue.push(FrameEvent{1, 1, almost, EventKind::SUBMIT}));
  assert(queue.push(FrameEvent{2, 1, 2, EventKind::HARDWARE_COMPLETE}));
  assert(queue.pop(row) && row.tick_ms == almost);
  assert(queue.pop(row) && row.tick_ms == 2);
}

void concurrent_one_producer_one_consumer() {
  constexpr uint32_t TOTAL = 10000;
  FrameEventSpsc queue;
  std::atomic<bool> producer_done{false};
  std::thread producer([&]() {
    for (uint32_t i = 1; i <= TOTAL; ++i)
      queue.push(FrameEvent{i, i, i, EventKind::SUBMIT});
    producer_done.store(true, std::memory_order_release);
  });
  uint32_t consumed = 0, last = 0;
  FrameEvent row{};
  while (!producer_done.load(std::memory_order_acquire)
         || queue.pending() != 0) {
    if (!queue.pop(row)) {
      std::this_thread::yield();
      continue;
    }
    assert(row.frame_id > last);
    last = row.frame_id;
    ++consumed;
  }
  producer.join();
  assert(consumed + queue.dropped_events() == TOTAL);
  assert(queue.complete_capture() == (queue.dropped_events() == 0));
}

int main() {
  empty_and_invalid();
  ordered_delivery();
  overflow_is_permanent();
  tick_wrap_preserved();
  concurrent_one_producer_one_consumer();
  std::cout << "LCD_FRAME_SPSC=PASS cases=5 host_not_esp32_isr\n";
}
