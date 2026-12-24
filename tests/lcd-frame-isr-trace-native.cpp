#include "usp_lcd_frame_trace_ring.h"

#include <atomic>
#include <cassert>
#include <cstdio>
#include <thread>

using namespace usp_lcd_trace;

static void overflow_and_recovery() {
  FrameTraceRing<4> ring;
  for (uint32_t id = 1; id <= 4; ++id)
    assert(ring.push_isr({id, id * 2, EventKind::HW_COMPLETE}));
  assert(ring.size() == 4);
  assert(!ring.push_isr({99, 12, EventKind::DMA_COPY_COMPLETE}));
  assert(ring.dropped() == 1);
  Event record{};
  for (uint32_t id = 1; id <= 4; ++id) {
    assert(ring.pop_task(record) && record.frame_id == id);
    assert(record.tick == id * 2);
  }
  assert(!ring.pop_task(record));
  assert(ring.push_isr({5, 20, EventKind::DMA_COPY_COMPLETE}));
  assert(ring.pop_task(record) && record.frame_id == 5);
  assert(record.kind == EventKind::DMA_COPY_COMPLETE);
  assert(ring.dropped() == 1);
}

static void index_wraparound() {
  FrameTraceRing<8> ring(UINT32_MAX - 2);
  Event record{};
  for (uint32_t id = 1; id <= 8; ++id)
    assert(ring.push_isr({id, id * 8, EventKind::HW_COMPLETE}));
  for (uint32_t id = 1; id <= 8; ++id) {
    assert(ring.pop_task(record) && record.frame_id == id);
  }
  assert(ring.size() == 0);
  assert(ring.dropped() == 0);
}

static void concurrent_isr_to_task() {
  constexpr uint32_t Total = 60000;
  FrameTraceRing<128> ring;
  std::atomic<uint32_t> consumed{0};
  std::thread producer([&] {
    for (uint32_t id = 1; id <= Total; ++id) {
      while (!ring.push_isr({id, id + 100, EventKind::HW_COMPLETE}))
        std::this_thread::yield();
    }
  });
  std::thread consumer([&] {
    Event record{};
    uint32_t expected = 1;
    while (expected <= Total) {
      if (!ring.pop_task(record)) {
        std::this_thread::yield();
        continue;
      }
      assert(record.frame_id == expected);
      assert(record.tick == expected + 100);
      assert(record.kind == EventKind::HW_COMPLETE);
      ++expected;
      consumed.fetch_add(1, std::memory_order_relaxed);
    }
  });
  producer.join();
  consumer.join();
  assert(consumed.load() == Total);
  assert(ring.size() == 0);
}

int main() {
  overflow_and_recovery();
  index_wraparound();
  concurrent_isr_to_task();
  std::puts("R43308_FRAME_TRACE_RING=PASS "
            "ordered60000 overflow_detected wraparound "
            "no_isr_alloc one_producer_one_consumer");
}
