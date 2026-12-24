#pragma once
// Experimental adapter only; not included by any firmware profile.
#include "memory-window-model.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"

namespace usp_memory_window {

constexpr uint32_t capabilities(Capability cap) {
  switch (cap) {
    case Capability::Internal8:
      return MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    case Capability::InternalDma8:
      return MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA | MALLOC_CAP_8BIT;
    case Capability::Psram8:
      return MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT;
  }
  return 0;
}

template <typename ContextReader>
struct EspIdfProvider {
  ContextReader &read_context;

  uint64_t clock_us() const {
    return static_cast<uint64_t>(esp_timer_get_time());
  }

  Context context() const { return read_context(); }

  Heap heap(Capability cap) const {
    multi_heap_info_t info{};
    heap_caps_get_info(&info, capabilities(cap));
    return {static_cast<uint32_t>(info.total_free_bytes),
            static_cast<uint32_t>(info.largest_free_block)};
  }
};

}  // namespace usp_memory_window
