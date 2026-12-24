// Offline future-only C++ model stress: does not access ESP32 hardware.
#include "usp_lcd_task_snapshot.h"
class TaskSnapshot : public usp::LcdTaskSnapshot {
 public:
  using usp::LcdTaskSnapshot::LcdTaskSnapshot;
  static constexpr uint32_t kCountLimit = kMaxCount;
  static constexpr uint32_t kEpochLimit = kEpochSentinel;
  void show(std::size_t page, bool accepted = true) noexcept {
    accept_page(page, accepted);
  }
};

#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>

void randomized_navigation() {
  TaskSnapshot snapshot;
  uint32_t random = 0x5a17bda1U;
  uint32_t expected = 0;
  std::size_t last = 0;
  bool seen = false;
  for (int step = 0; step < 100000; ++step) {
    random = random * 1664525U + 1013904223U;
    const std::size_t page = (random >> 8) % 16U;
    const bool accepted = (random % 7U) != 0;
    snapshot.show(page, accepted);
    if (accepted && !seen) {
      seen = true;
      last = page;
    } else if (accepted && seen && page != last) {
      last = page;
      ++expected;
    }
    assert(snapshot.count() == expected);
    assert(snapshot.epoch() == expected);
    assert(!snapshot.exhausted());
  }
  std::printf("RANDOMIZED_PAGE_REQUESTS=PASS cases=100000 changes=%u\n", expected);
}

void boundary_navigation() {
  TaskSnapshot max_count(TaskSnapshot::kCountLimit - 2, 3);
  max_count.show(0);
  for (std::size_t page = 1; page < 8; ++page) {
    max_count.show(page);
    assert(max_count.count() <= TaskSnapshot::kCountLimit);
  }
  assert(max_count.exhausted());
  assert(max_count.count() == TaskSnapshot::kCountLimit);
  assert(max_count.epoch() == 10);
  TaskSnapshot max_epoch(3, TaskSnapshot::kEpochLimit - 2);
  max_epoch.show(0);
  for (std::size_t page = 1; page < 8; ++page) {
    max_epoch.show(page);
    assert(max_epoch.epoch() <= TaskSnapshot::kEpochLimit);
  }
  assert(max_epoch.exhausted());
  assert(max_epoch.epoch() == TaskSnapshot::kEpochLimit);
  assert(max_epoch.count() == 10);
  std::puts("BOUNDARY_PAGE_REQUESTS=PASS tests=2");
}

int main() {
  randomized_navigation();
  boundary_navigation();
  return 0;
}
