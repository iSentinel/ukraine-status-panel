#pragma once

#if defined(ESP_PLATFORM)
#error "Host-only atomic SPSC rejected on Xtensa; use an ISR-safe queue"
#endif

#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>

namespace usp_lcd_trace {

/** One ISR producer, one task consumer, bounded and allocation-free. */
enum class EventKind : uint8_t {
  HW_COMPLETE = 1,
  DMA_COPY_COMPLETE = 2,
};

struct Event {
  uint32_t frame_id;
  uint32_t tick;
  EventKind kind;
};

/** The ISR may push; a task drains the ring. Never supports two writers. */
template <size_t Capacity>
class FrameTraceRing {
 public:
  static_assert(Capacity >= 2, "At least two event slots are required");
  static_assert(std::atomic<uint32_t>::is_always_lock_free,
                "32-bit atomics must be lock-free on the target");

  explicit FrameTraceRing(uint32_t initial_index = 0)
      : head_(initial_index), tail_(initial_index) {}

  /** Constant-time path: no heap, mutex, wait, log or callback. */
  bool push_isr(Event event) {
    const uint32_t head = head_.load(std::memory_order_relaxed);
    const uint32_t tail = tail_.load(std::memory_order_acquire);
    if (uint32_t(head - tail) >= Capacity) {
      dropped_.fetch_add(1, std::memory_order_relaxed);
      return false;
    }
    buffer_[head % Capacity] = event;
    head_.store(head + 1, std::memory_order_release);
    return true;
  }

  /** The consumer sees only events published by the ISR. */
  bool pop_task(Event &result) {
    const uint32_t tail = tail_.load(std::memory_order_relaxed);
    const uint32_t head = head_.load(std::memory_order_acquire);
    if (tail == head) return false;
    result = buffer_[tail % Capacity];
    tail_.store(tail + 1, std::memory_order_release);
    return true;
  }

  uint32_t dropped() const {
    return dropped_.load(std::memory_order_acquire);
  }

  uint32_t size() const {
    const uint32_t head = head_.load(std::memory_order_acquire);
    const uint32_t tail = tail_.load(std::memory_order_acquire);
    return uint32_t(head - tail);
  }

 private:
  std::array<Event, Capacity> buffer_{};
  std::atomic<uint32_t> head_;
  std::atomic<uint32_t> tail_;
  std::atomic<uint32_t> dropped_{0};
};

}  // namespace usp_lcd_trace
