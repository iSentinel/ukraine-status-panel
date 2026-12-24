#include "memory-window-combined.h"
#include <cassert>
#include <cstdio>

using namespace usp_memory_window;

struct Mock {
  uint64_t time{100};
  uint32_t epoch{1};
  unsigned heaps{}, contexts{}, pages{};
  uint64_t step{10};
  bool pre_valid{true}, post_valid{true}, change_page{}, change_rgb{};
  bool mismatched_epoch{}, invalid_heap{}, reverse_clock{};
  uint64_t clock_us() {
    time += step;
    return reverse_clock && heaps == 2 ? 1 : time;
  }
  Context context() {
    ++contexts;
    return {epoch + (mismatched_epoch ? 1U : 0U),
            change_rgb && contexts == 2 ? 1U : 0U, 0};
  }
  Heap heap(Capability) {
    ++heaps;
    return {100, invalid_heap ? 101U : 50U};
  }
  PageGate operator()() {
    ++pages;
    return {pages == 1 ? pre_valid : post_valid,
            epoch + (change_page && pages == 2 ? 1U : 0U)};
  }
};

void check(Mock m, CombinedStatus expected, bool captured = true,
           uint64_t budget = 100) {
  const auto result = capture_checked(m, m, budget);
  assert(result.status == expected && result.captured == captured);
  assert(m.heaps == (captured ? 3U : 0U));
}

int main() {
  check({}, CombinedStatus::Reviewable);
  check({}, CombinedStatus::InvalidBudget, false, 0);
  Mock m;
  m.pre_valid = false;
  check(m, CombinedStatus::InvalidPageBefore, false);
  m = {}; m.post_valid = false;
  check(m, CombinedStatus::InvalidPageAfter);
  m = {}; m.change_page = true;
  check(m, CombinedStatus::ContextChanged);
  m = {}; m.change_rgb = true;
  check(m, CombinedStatus::ContextChanged);
  m = {}; m.mismatched_epoch = true;
  check(m, CombinedStatus::ContextChanged);
  m = {}; m.invalid_heap = true;
  check(m, CombinedStatus::InvalidHeap);
  m = {}; m.reverse_clock = true;
  check(m, CombinedStatus::InvalidClock);
  m = {}; m.step = 100;
  check(m, CombinedStatus::OverBudget);
  std::puts("MEMORY_COMBINED=PASS positive=1 negative=9");
}
