#pragma once
// Future-only single-owner diagnostic ring. Not ISR-safe or production code.
#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>

namespace usp_lcd_future {

enum class EventKind : uint8_t {
  SUBMIT = 0,
  HARDWARE_COMPLETE = 1,
  LVGL_READY = 2,
  RGB_RESTART = 3,
};

struct FrameEvent {
  uint32_t sequence{};
  uint32_t frame_id{};
  uint32_t tick_ms{};
  EventKind kind{};
};

class FrameEventRing {
 public:
  static constexpr std::size_t CAPACITY = 64;
  using Items = std::array<FrameEvent, CAPACITY>;

  bool push(uint32_t frame_id, uint32_t tick_ms, EventKind kind) {
    // Called only from one owner; callback/ISR producers require
    // an independently reviewed thread-safe transport, not this.
    if (frame_id == 0 || static_cast<uint8_t>(kind) > 3) return false;
    items_[head_] = FrameEvent{sequence_, frame_id, tick_ms, kind};
    if (sequence_ < std::numeric_limits<uint32_t>::max()) ++sequence_;
    head_ = (head_ + 1) % CAPACITY;
    if (size_ < CAPACITY) {
      ++size_;
    } else if (lost_ < std::numeric_limits<uint32_t>::max()) {
      ++lost_;
    }
    return true;
  }

  std::size_t copy_chronological(Items &out) const {
    // Call only from the same owner; no live cross-core reads.
    const std::size_t start = size_ == CAPACITY ? head_ : 0;
    for (std::size_t i = 0; i < size_; ++i)
      out[i] = items_[(start + i) % CAPACITY];
    return size_;
  }

  uint32_t lost_events() const { return lost_; }
  bool complete_capture() const { return lost_ == 0; }
  std::size_t size() const { return size_; }

 private:
  Items items_{};
  std::size_t head_{};
  std::size_t size_{};
  uint32_t sequence_{};
  uint32_t lost_{};
};

}  // namespace usp_lcd_future
