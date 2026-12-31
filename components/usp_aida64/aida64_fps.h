#pragma once
// Frame rate of the last minute, for the graph on the PC page.
// Taken from USP Mini (src/MiniAida64Fps.h).
#include "aida64_stream.h"

namespace esphome::usp_aida64 {
// One reading per second, no allocation or writes to the memory of settings. Missing readings
// break the graph instead of being mistaken for zero FPS.
class Aida64FpsHistory {
 public:
  static constexpr uint8_t kCount = 60;
  static constexpr uint16_t kMissing = UINT16_MAX;
  void clear() { count_ = next_ = 0; }
  void update(uint32_t now, const Aida64Sample& sample) {
    if (!(sample.valid & (1u << kAidaFps)) || sample.values[kAidaFps] <= 0) {
      clear();
      return;
    }
    if (!count_ || now - last_ >= kCount * 1000u) {
      clear();
      last_ = now;
    } else {
      // Keep the original second boundaries despite variable delivery times.
      if (now - last_ < 1000) return;
      last_ += 1000;
      while (now - last_ >= 1000) {
        push(kMissing);
        last_ += 1000;
      }
    }
    push(uint16_t((sample.values[kAidaFps] + 50) / 100));
  }
  // Start of the latest occupied second, used as a redraw stamp.
  uint32_t lastSampleMs() const { return last_; }
  uint8_t count() const { return count_; }
  uint16_t at(uint8_t i) const {
    if (i >= count_) return kMissing;
    const unsigned index = next_ + kCount - count_ + i;
    return values_[index >= kCount ? index - kCount : index];
  }
 private:
  void push(uint16_t value) {
    values_[next_] = value;
    if (++next_ == kCount) next_ = 0;
    if (count_ < kCount) ++count_;
  }
  // push() initializes each slot before at() can expose it.
  uint16_t values_[kCount];
  uint32_t last_ = 0;
  uint8_t count_ = 0, next_ = 0;
};

// Lowest and average frame rate of the kept minute; `known` is false
// while the history holds no reading.
struct Aida64FpsStats {
  uint16_t low = 0, mean = 0;
  bool known = false;
};
inline Aida64FpsStats aidaFpsStats(const Aida64FpsHistory& history) {
  Aida64FpsStats stats;
  uint32_t sum = 0;
  uint8_t used = 0;
  for (uint8_t i = 0; i < history.count(); ++i) {
    const uint16_t v = history.at(i);
    if (v == Aida64FpsHistory::kMissing) continue;
    if (!used || v < stats.low) stats.low = v;
    sum += v;
    ++used;
  }
  if (used) stats.mean = uint16_t((sum + used / 2) / used);
  stats.known = used != 0;
  return stats;
}

}  // namespace esphome::usp_aida64
