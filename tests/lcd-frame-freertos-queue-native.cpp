#include "usp_lcd_frame_static_queue.h"

#include <atomic>
#include <cassert>
#include <cstdio>
#include <thread>

using namespace usp_lcd_trace;

static void loss_and_recovery() {
  StaticIsrFrameQueue<4> events;
  FrameEvent row{};
  BaseType_t woken = pdFALSE;
  assert(!events.push_isr({1, 1, 1}, &woken));
  assert(events.setup_task());
  assert(events.setup_task());
  assert(events.ready());
  for (uint32_t i = 1; i <= 4; ++i)
    assert(events.push_isr({i, 100 + i, 1}, &woken));
  assert(!events.push_isr({9, 109, 1}, &woken));
  assert(events.lost_task() == 1);
  for (uint32_t i = 1; i <= 4; ++i) {
    assert(events.pop_task(row) && row.frame_id == i);
    assert(row.tick == 100 + i);
  }
  assert(!events.pop_task(row));
  assert(events.push_isr({5, 105, 2}, &woken));
  assert(events.pop_task(row) && row.event_kind == 2);
  assert(events.lost_task() == 1);
}

static void concurrent_task_drain() {
  constexpr uint32_t Total = 60000;
  StaticIsrFrameQueue<128> events;
  assert(events.setup_task());
  std::atomic<bool> done{false};
  std::thread producer([&] {
    BaseType_t woken = pdFALSE;
    for (uint32_t id = 1; id <= Total; ++id) {
      while (!events.push_isr({id, id + 100, 1}, &woken))
        std::this_thread::yield();
    }
    done.store(true);
  });
  std::thread consumer([&] {
    FrameEvent row{};
    uint32_t expected = 1;
    while (expected <= Total) {
      if (!events.pop_task(row)) {
        std::this_thread::yield();
        continue;
      }
      assert(row.frame_id == expected);
      assert(row.tick == expected + 100);
      ++expected;
    }
  });
  producer.join();
  consumer.join();
  assert(done.load());
  FrameEvent empty{};
  assert(!events.pop_task(empty));
}

int main() {
  loss_and_recovery();
  concurrent_task_drain();
  std::puts("R43308_FREERTOS_STATIC_QUEUE_HOST=PASS "
            "ordered60000 loss_visible static_allocation");
}
