#pragma once
// Future-only LVGL-task snapshot, not installed in the ESP32 firmware.
#include <cstddef>
#include <cstdint>
#include <cstdio>

namespace usp {

class LcdTaskSnapshot {
 public:
  static constexpr uint32_t kMaxCount = uint32_t{1} << 24;
  static constexpr uint32_t kEpochSentinel = kMaxCount - 1;

  explicit LcdTaskSnapshot(uint32_t count = 0, uint32_t epoch = 0) noexcept
      : count_(count > kMaxCount ? kMaxCount : count),
        epoch_(epoch > kEpochSentinel ? kEpochSentinel : epoch),
        exhausted_(count >= kMaxCount || epoch >= kEpochSentinel) {}

  bool accept_page(std::size_t index, bool valid = true) noexcept {
    if (!valid) return false;
    if (!has_page_) {
      has_page_ = true;
      last_page_ = index;
      return false;
    }
    if (index == last_page_) return false;
    last_page_ = index;
    if (count_ < kMaxCount) ++count_;
    if (epoch_ < kEpochSentinel) ++epoch_;
    exhausted_ = count_ >= kMaxCount || epoch_ >= kEpochSentinel;
    return true;
  }

  bool format(char* output, std::size_t capacity) const noexcept {
    if (output == nullptr || capacity == 0) return false;
    const int written = std::snprintf(
        output, capacity, "v1:%u:%u:%u",
        static_cast<unsigned>(epoch_),
        static_cast<unsigned>(count_), exhausted_ ? 1U : 0U);
    return written > 0 && static_cast<std::size_t>(written) < capacity;
  }

  uint32_t count() const noexcept { return count_; }
  uint32_t epoch() const noexcept { return epoch_; }
  bool exhausted() const noexcept { return exhausted_; }
  bool has_baseline() const noexcept { return has_page_; }
  std::size_t last_page() const noexcept { return last_page_; }

 private:
  std::size_t last_page_{0};
  uint32_t count_{0};
  uint32_t epoch_{0};
  bool has_page_{false};
  bool exhausted_{false};
};

}  // namespace usp
