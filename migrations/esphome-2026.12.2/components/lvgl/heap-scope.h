#pragma once
// Experimental reduced scope. Never reports a PSRAM largest-block value.
// The budget is an elapsed-time rejection gate, not a preemption guarantee.
#include "memory-window-model.h"

namespace usp_heap_scope {
using usp_memory_window::Capability;
using usp_memory_window::Context;
using usp_memory_window::Heap;
using usp_memory_window::Result;
using usp_memory_window::valid_heap;

struct Snapshot {
  uint64_t start{}, internal_done{}, dma_done{}, psram_free_done{}, end{};
  Heap internal{}, dma{};
  uint32_t psram_free{};
  Context before{}, after{};
};

template <typename Provider>
Snapshot capture(Provider &p) {
  Snapshot s{};
  s.start = p.clock_us();
  s.before = p.context();
  s.internal = p.heap(Capability::Internal8);
  s.internal_done = p.clock_us();
  s.dma = p.heap(Capability::InternalDma8);
  s.dma_done = p.clock_us();
  // This provider contract is intentionally distinct from heap(Psram8).
  s.psram_free = p.psram_free_only();
  s.psram_free_done = p.clock_us();
  s.after = p.context();
  s.end = p.clock_us();
  return s;
}

inline Result validate(const Snapshot &s, uint64_t budget_us) {
  if (s.internal_done < s.start || s.dma_done < s.internal_done ||
      s.psram_free_done < s.dma_done || s.end < s.psram_free_done)
    return Result::InvalidClock;
  if (budget_us == 0 || s.end - s.start > budget_us)
    return Result::OverBudget;
  if (!valid_heap(s.internal) || !valid_heap(s.dma))
    return Result::InvalidHeap;
  if (s.before.page_generation != s.after.page_generation ||
      s.before.late_frames != s.after.late_frames ||
      s.before.hard_restarts != s.after.hard_restarts)
    return Result::ContextChanged;
  return Result::Reviewable;
}
}  // namespace usp_heap_scope
