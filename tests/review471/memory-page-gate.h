#pragma once
// Experimental host/target adapter; not linked into the installed firmware.
#include "memory-window-model.h"
#include "../../include/usp_lcd_task_snapshot.h"

namespace usp_memory_window {
struct PageGate {
  bool valid{};
  uint32_t epoch{};
};

inline PageGate page_gate(const usp::LcdTaskSnapshot &page) {
  return {page.has_baseline() && !page.exhausted(), page.epoch()};
}

inline bool same_context(PageGate before, PageGate after) {
  return before.valid && after.valid && before.epoch == after.epoch;
}

}  // namespace usp_memory_window
