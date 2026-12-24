#pragma once
// Future-only ESP32-S3 task ownership guard; not compiled into the device.
#include "usp_lcd_freertos_mailbox.h"
#include "freertos/task.h"
#include <cstddef>

namespace usp {

class LcdGuardedPagePublisher {
 public:
  bool bind_current_task() noexcept {
    TaskHandle_t candidate = xTaskGetCurrentTaskHandle();
    if (candidate == nullptr) return false;
    portENTER_CRITICAL(&owner_lock_);
    if (owner_ == nullptr) owner_ = candidate;
    const bool accepted = owner_ == candidate;
    portEXIT_CRITICAL(&owner_lock_);
    return accepted;
  }

  bool show(std::size_t page, bool valid = true) noexcept {
    if (!on_owner_task()) return false;
    state_.accept_page(page, valid);
    if (!state_.has_baseline()) return false;
    return mailbox_.publish(state_);
  }

  bool read(char *output, std::size_t capacity) noexcept {
    return mailbox_.copy(output, capacity);
  }

 private:
  bool on_owner_task() noexcept {
    TaskHandle_t current = xTaskGetCurrentTaskHandle();
    portENTER_CRITICAL(&owner_lock_);
    const bool accepted = owner_ != nullptr && owner_ == current;
    portEXIT_CRITICAL(&owner_lock_);
    return accepted;
  }

  TaskHandle_t owner_{nullptr};
  portMUX_TYPE owner_lock_ = portMUX_INITIALIZER_UNLOCKED;
  LcdTaskSnapshot state_{};
  LcdSnapshotMailbox mailbox_{};
};

}  // namespace usp
