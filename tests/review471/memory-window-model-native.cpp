#include "memory-window-model.h"
#include <cassert>
#include <cstdio>

using namespace usp_memory_window;

struct Mock {
  uint64_t time = 100;
  unsigned calls = 0;
  unsigned reads = 0;
  uint64_t step = 20;
  bool change = false;
  uint64_t clock_us() { time += step; return time; }
  Context context() {
    ++reads;
    return {static_cast<uint32_t>(change ? reads : 1), 0, 0};
  }
  Heap heap(Capability cap) {
    assert(static_cast<unsigned>(cap) == calls++);
    return {40000, 17000};
  }
};

int main() {
  Mock mock;
  const auto good = capture(mock);
  assert(mock.calls == 3 && mock.reads == 2);
  assert(validate(good, 200) == Result::Reviewable);
  assert(validate(good, 79) == Result::OverBudget);
  assert(validate(good, 0) == Result::OverBudget);
  auto bad = good;
  bad.dma_done_us = bad.started_us - 1;
  assert(validate(bad, 200) == Result::InvalidClock);
  bad = good;
  bad.psram.largest_bytes = bad.psram.free_bytes + 1;
  assert(validate(bad, 200) == Result::InvalidHeap);
  bad = good;
  ++bad.after.late_frames;
  assert(validate(bad, 200) == Result::ContextChanged);
  bad = good;
  ++bad.after.hard_restarts;
  assert(validate(bad, 200) == Result::ContextChanged);
  Mock changing;
  changing.change = true;
  assert(validate(capture(changing), 200) == Result::ContextChanged);
  Mock slow;
  slow.step = 100;
  assert(validate(capture(slow), 200) == Result::OverBudget);
  // Zero free bytes are pressure evidence, not malformed evidence.
  bad = good;
  bad.dma = {0, 0};
  assert(validate(bad, 200) == Result::Reviewable);
  std::puts("MEMORY_WINDOW_MODEL=PASS positive=2 negative=8");
}
