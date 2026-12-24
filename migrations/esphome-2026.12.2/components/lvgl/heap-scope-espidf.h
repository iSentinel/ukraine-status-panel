#pragma once
#include "heap-scope.h"
#include "memory-window-espidf.h"

namespace usp_heap_scope {
template <typename ContextReader>
struct Provider {
  usp_memory_window::EspIdfProvider<ContextReader> base;
  uint64_t clock_us() const { return base.clock_us(); }
  Context context() const { return base.context(); }
  Heap heap(Capability cap) const {
    // Fail closed for an unsupported full PSRAM request.
    if (cap == Capability::Psram8) return {0, 1};
    return base.heap(cap);
  }
  uint32_t psram_free_only() const {
    return static_cast<uint32_t>(
        heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  }
};
}  // namespace usp_heap_scope
