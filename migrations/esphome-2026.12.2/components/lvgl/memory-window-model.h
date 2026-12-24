#pragma once

// Host-only design model. Not included in any ESPHome configuration.
#include <cstdint>
#include <type_traits>

namespace usp_memory_window {
enum class Capability { Internal8, InternalDma8, Psram8 };

struct Heap {
  uint32_t free_bytes{};
  uint32_t largest_bytes{};
};

struct Context {
  uint32_t page_generation{};
  uint32_t late_frames{};
  uint32_t hard_restarts{};
};

struct Snapshot {
  uint64_t started_us{};
  uint64_t internal_done_us{};
  uint64_t dma_done_us{};
  uint64_t psram_done_us{};
  uint64_t ended_us{};
  Heap internal{}, dma{}, psram{};
  Context before{}, after{};
};

enum class Result {
  Reviewable, InvalidClock, OverBudget, InvalidHeap, ContextChanged
};

constexpr bool valid_heap(const Heap &heap) {
  return heap.largest_bytes <= heap.free_bytes;
}

inline Result validate(const Snapshot &s, uint64_t budget_us) {
  if (s.internal_done_us < s.started_us ||
      s.dma_done_us < s.internal_done_us ||
      s.psram_done_us < s.dma_done_us ||
      s.ended_us < s.psram_done_us)
    return Result::InvalidClock;
  if (budget_us == 0 || s.ended_us - s.started_us > budget_us)
    return Result::OverBudget;
  if (!valid_heap(s.internal) || !valid_heap(s.dma) ||
      !valid_heap(s.psram))
    return Result::InvalidHeap;
  if (s.before.page_generation != s.after.page_generation ||
      s.before.late_frames != s.after.late_frames ||
      s.before.hard_restarts != s.after.hard_restarts)
    return Result::ContextChanged;
  return Result::Reviewable;
}

template <typename Provider>
Snapshot capture(Provider &p) {
  // No allocation or global application lock. Each heap query has its own
  // completion timestamp. Other tasks can allocate during the window.
  Snapshot s{};
  s.started_us = p.clock_us();
  s.before = p.context();
  s.internal = p.heap(Capability::Internal8);
  s.internal_done_us = p.clock_us();
  s.dma = p.heap(Capability::InternalDma8);
  s.dma_done_us = p.clock_us();
  s.psram = p.heap(Capability::Psram8);
  s.psram_done_us = p.clock_us();
  s.after = p.context();
  s.ended_us = p.clock_us();
  return s;
}
static_assert(std::is_trivially_copyable<Snapshot>::value,
              "Snapshot must remain fixed-size data");
}  // namespace usp_memory_window
