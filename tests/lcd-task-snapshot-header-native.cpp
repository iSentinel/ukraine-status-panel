#include "usp_lcd_task_snapshot.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <limits>
#include <type_traits>

int main() {
  static_assert(std::is_trivially_copyable<usp::LcdTaskSnapshot>::value,
                "Task diagnostic model must have no dynamic state");
  char buffer[48]{};
  usp::LcdTaskSnapshot snap;
  assert(!snap.accept_page(0));
  assert(!snap.accept_page(0));
  assert(snap.accept_page(2));
  assert(snap.accept_page(0));  // A->B->A is two transitions.
  assert(snap.count() == 2 && snap.epoch() == 2);
  assert(!snap.accept_page(9, false));
  assert(snap.count() == 2 && snap.last_page() == 0);
  assert(snap.format(buffer, sizeof(buffer)));
  assert(std::strcmp(buffer, "v1:2:2:0") == 0);
  assert(!snap.format(buffer, 4));
  assert(!snap.format(nullptr, sizeof(buffer)));
  usp::LcdTaskSnapshot full(usp::LcdTaskSnapshot::kMaxCount, 0);
  assert(full.exhausted() && full.count() == usp::LcdTaskSnapshot::kMaxCount);
  assert(full.accept_page(0) == false && full.accept_page(1));
  assert(full.format(buffer, sizeof(buffer)));
  assert(std::strcmp(buffer, "v1:1:16777216:1") == 0);
  usp::LcdTaskSnapshot generation(
      1, usp::LcdTaskSnapshot::kEpochSentinel);
  assert(generation.exhausted());
  assert(generation.format(buffer, sizeof(buffer)));
  assert(std::strcmp(buffer, "v1:16777215:1:1") == 0);
  usp::LcdTaskSnapshot overflow(
      std::numeric_limits<uint32_t>::max(),
      std::numeric_limits<uint32_t>::max());
  assert(overflow.exhausted() &&
         overflow.count() == usp::LcdTaskSnapshot::kMaxCount &&
         overflow.epoch() == usp::LcdTaskSnapshot::kEpochSentinel);
  std::puts("FUTURE_LVGL_TASK_SNAPSHOT_HEADER_HOST=PASS");
  return 0;
}
