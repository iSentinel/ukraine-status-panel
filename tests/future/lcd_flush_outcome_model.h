#pragma once
// Isolated offline diagnostic model, NOT part of the ESP32 firmware.
#include <cstdint>

namespace usp_lcd_future {

enum class Outcome : uint8_t {
  IMMEDIATE_READY,
  PENDING_FRAME,
  FRAME_CONFIRMED,
  LATE_FRAME_CONFIRMED,
  UNCONFIRMED_TIMEOUT,
  INVALID_TRANSITION,
};

struct Totals {
  uint32_t flushes{};
  uint32_t lvgl_ready{};
  uint32_t hardware_confirmed{};
  uint32_t nonlast_or_paused{};
  uint32_t submit_failed{};
  uint32_t late_confirmed{};
  uint32_t hard_restarts{};
  uint32_t unconfirmed_after_restart{};
  uint32_t invalid_transitions{};
};

// Model the current display's single owner. Hardware confirmation is
// independent from an LVGL ready call that only unblocks the renderer.
class FlushOutcome {
 public:
  Outcome flush(bool last, bool paused, bool submitted = true) {
    if (pending_) return invalid_();
    ++totals_.flushes;
    if (paused || !last) {
      ++totals_.nonlast_or_paused;
      ++totals_.lvgl_ready;
      return Outcome::IMMEDIATE_READY;
    }
    if (!submitted) {
      ++totals_.submit_failed;
      ++totals_.lvgl_ready;
      return Outcome::IMMEDIATE_READY;
    }
    pending_ = true;
    return Outcome::PENDING_FRAME;
  }

  Outcome wait(bool normal, bool late, bool restart_succeeded) {
    if (!pending_) return invalid_();
    pending_ = false;
    ++totals_.lvgl_ready;
    if (normal || late) {
      ++totals_.hardware_confirmed;
      if (late && !normal) ++totals_.late_confirmed;
      return normal ? Outcome::FRAME_CONFIRMED
                    : Outcome::LATE_FRAME_CONFIRMED;
    }
    ++totals_.hard_restarts;
    if (!restart_succeeded) ++totals_.unconfirmed_after_restart;
    return Outcome::UNCONFIRMED_TIMEOUT;
  }

  bool pending() const { return pending_; }
  Totals totals() const { return totals_; }

 private:
  Outcome invalid_() {
    ++totals_.invalid_transitions;
    return Outcome::INVALID_TRANSITION;
  }
  Totals totals_{};
  bool pending_{};
};

}  // namespace usp_lcd_future
