#pragma once
// Future-only ESP-IDF task-context diagnostic handoff. Not installed.
#include "usp_lcd_task_snapshot.h"
#include "freertos/FreeRTOS.h"
#include "freertos/portmacro.h"
#include <cstddef>
#include <cstring>

namespace usp {

class LcdSnapshotMailbox {
 public:
  static constexpr std::size_t kCapacity = 48U;

  LcdSnapshotMailbox() noexcept = default;
  LcdSnapshotMailbox(const LcdSnapshotMailbox &) = delete;
  LcdSnapshotMailbox &operator=(const LcdSnapshotMailbox &) = delete;

  bool publish(const LcdTaskSnapshot &snapshot) noexcept {
    if (!snapshot.has_baseline()) return false;
    char next[kCapacity]{};
    if (!snapshot.format(next, sizeof(next))) return false;
    portENTER_CRITICAL(&lock_);
    std::memcpy(payload_, next, sizeof(payload_));
    valid_ = true;
    portEXIT_CRITICAL(&lock_);
    return true;
  }

  bool copy(char *output, std::size_t capacity) noexcept {
    if (output == nullptr || capacity == 0) return false;
    if (capacity < kCapacity) {
      output[0] = '\0';
      return false;
    }
    portENTER_CRITICAL(&lock_);
    const bool ready = valid_;
    if (ready) std::memcpy(output, payload_, sizeof(payload_));
    portEXIT_CRITICAL(&lock_);
    if (!ready) output[0] = '\0';
    return ready;
  }

 private:
  portMUX_TYPE lock_ = portMUX_INITIALIZER_UNLOCKED;
  char payload_[kCapacity]{};
  bool valid_{false};
};

}  // namespace usp
