// Host-only regression for the future LVGL page-generation producer.
#include "../../include/usp_lcd_task_snapshot.h"
#include "memory-window-model.h"
#include <cassert>
#include <cstdio>

using usp::LcdTaskSnapshot;
using namespace usp_memory_window;

int main() {
  LcdTaskSnapshot epoch;
  // Track the last accepted target independently of current_page_,
  // which next/prev may update before show_page() runs.
  assert(!epoch.accept_page(0));
  assert(epoch.has_baseline());
  assert(epoch.epoch() == 0);
  assert(epoch.accept_page(1));
  assert(epoch.epoch() == 1);
  assert(!epoch.accept_page(1));
  assert(!epoch.accept_page(99, false));
  assert(epoch.last_page() == 1);
  assert(epoch.epoch() == 1);
  assert(epoch.accept_page(3));  // Skip hidden page 2.
  assert(epoch.accept_page(1));  // A -> B -> A must not compare equal.
  assert(epoch.epoch() == 3);
  Snapshot sample{};
  sample.before.page_generation = 1;
  sample.after.page_generation = epoch.epoch();
  assert(validate(sample, 100) == Result::ContextChanged);
  LcdTaskSnapshot exhausted(0, LcdTaskSnapshot::kEpochSentinel - 1);
  assert(!exhausted.accept_page(0));
  assert(exhausted.accept_page(1));
  assert(exhausted.exhausted());
  assert(exhausted.accept_page(2));
  assert(exhausted.epoch() == LcdTaskSnapshot::kEpochSentinel);
  // A saturated generation cannot prove stability; the future
  // adapter must refuse it rather than compare equal endpoints.
  assert(exhausted.exhausted());
  std::puts("MEMORY_PAGE_GENERATION=PASS baseline repeat invalid skip ABA saturation");
}
