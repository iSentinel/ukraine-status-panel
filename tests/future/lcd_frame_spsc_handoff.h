#pragma once
// Future-only host SPSC model. NOT verified for Xtensa or ISR use.
#include "lcd_frame_event_ring.h"
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <limits>

namespace usp_lcd_future {

class FrameEventSpsc {
 public:
  static constexpr uint32_t CAPACITY = 64;

  bool push(const FrameEvent &event) {
    // ONE producer only, never call from multiple interrupts or tasks.
    if (!event.frame_id || static_cast<uint8_t>(event.kind) > 3) return false;
    const uint32_t head = write_.load(std::memory_order_relaxed);
    const uint32_t tail = read_.load(std::memory_order_acquire);
    if (head - tail >= CAPACITY) {
      // Only this producer updates the count; publish via release store.
      // Avoid target helper-based atomic fetch_add in the callback path.
      if (dropped_local_ < std::numeric_limits<uint32_t>::max())
        ++dropped_local_;
      dropped_.store(dropped_local_, std::memory_order_release);
      overflow_.store(true, std::memory_order_release);
      return false;
    }
    buffer_[head % CAPACITY] = event;
    write_.store(head + 1, std::memory_order_release);
    return true;
  }

  bool pop(FrameEvent &event) {
    // ONE consumer only, never call concurrently from two LVGL tasks.
    const uint32_t tail = read_.load(std::memory_order_relaxed);
    const uint32_t head = write_.load(std::memory_order_acquire);
    if (tail == head) return false;
    event = buffer_[tail % CAPACITY];
    read_.store(tail + 1, std::memory_order_release);
    return true;
  }

  uint32_t dropped_events() const {
    return dropped_.load(std::memory_order_acquire);
  }
  bool complete_capture() const {
    return !overflow_.load(std::memory_order_acquire);
  }
  std::size_t pending() const {
    const auto head = write_.load(std::memory_order_acquire);
    const auto tail = read_.load(std::memory_order_acquire);
    return head - tail;
  }

 private:
  std::array<FrameEvent, CAPACITY> buffer_{};
  std::atomic<uint32_t> write_{0};
  std::atomic<uint32_t> read_{0};
  uint32_t dropped_local_{0};  // Single producer ownership.
  std::atomic<uint32_t> dropped_{0};
  std::atomic<bool> overflow_{false};
};

}  // namespace usp_lcd_future
