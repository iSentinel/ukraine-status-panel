#pragma once
// Host-only rate limiter; no target timing assumptions or integration.
#include <cstdint>

namespace usp_memory_window {
class Schedule {
 public:
  explicit Schedule(uint64_t interval_us, uint32_t limit)
      : interval_(interval_us), remaining_(limit),
        enabled_(interval_us > 0 && limit > 0) {}

  bool admit(uint64_t now, bool display_busy) {
    if (!enabled_ || in_flight_) return false;
    if (seen_ && now < last_) {
      enabled_ = false;
      return false;
    }
    last_ = now;
    seen_ = true;
    if (display_busy || (sampled_ && now - previous_ < interval_))
      return false;
    previous_ = now;
    sampled_ = true;
    in_flight_ = true;
    --remaining_;
    return true;
  }

  void complete(bool within_budget) {
    if (!in_flight_) {
      enabled_ = false;
      return;
    }
    in_flight_ = false;
    if (!within_budget || remaining_ == 0) enabled_ = false;
  }

  bool enabled() const { return enabled_; }

 private:
  uint64_t interval_, last_{}, previous_{};
  uint32_t remaining_;
  bool enabled_, seen_{}, sampled_{}, in_flight_{};
};
}  // namespace usp_memory_window
