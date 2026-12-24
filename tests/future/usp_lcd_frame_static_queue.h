#pragma once

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/portmacro.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>

namespace usp_lcd_trace {

/** One hardware callback record, deliberately fixed size. */
struct FrameEvent {
  uint32_t frame_id;
  uint32_t tick;
  uint8_t event_kind;
  uint8_t reserved[3]{};
};

/** Static FreeRTOS queue: one ISR writer and a single task reader. */
template <size_t Capacity>
class StaticIsrFrameQueue {
 public:
  static_assert(Capacity >= 2 && Capacity <= 256,
                "Bound the diagnostic RAM allocation");
  static_assert(sizeof(FrameEvent) == 12,
                "The ISR record format must not drift");

  /** Initialize before installing the callback; never in an ISR. */
  bool setup_task() {
    if (queue_ != nullptr) return true;
    queue_ = xQueueCreateStatic(
        static_cast<UBaseType_t>(Capacity),
        static_cast<UBaseType_t>(sizeof(FrameEvent)),
        storage_.data(), &queue_storage_);
    return queue_ != nullptr;
  }

  /** Constant-time bounded enqueue with FreeRTOS ISR-safe API. */
  bool push_isr(const FrameEvent &event, BaseType_t *task_woken) {
    if (queue_ == nullptr || task_woken == nullptr) return false;
    if (xQueueSendFromISR(queue_, &event, task_woken) == pdTRUE)
      return true;
    portENTER_CRITICAL_ISR(&lost_mux_);
    if (lost_ != std::numeric_limits<uint32_t>::max()) ++lost_;
    portEXIT_CRITICAL_ISR(&lost_mux_);
    return false;
  }

  /** Nonblocking, task-only drain. */
  bool pop_task(FrameEvent &event) {
    return queue_ != nullptr &&
           xQueueReceive(queue_, &event, 0) == pdTRUE;
  }

  /** Read the cumulative overrun count from task context only. */
  uint32_t lost_task() {
    portENTER_CRITICAL(&lost_mux_);
    const uint32_t value = lost_;
    portEXIT_CRITICAL(&lost_mux_);
    return value;
  }

  bool ready() const { return queue_ != nullptr; }

 private:
  StaticQueue_t queue_storage_{};
  std::array<uint8_t, Capacity * sizeof(FrameEvent)> storage_{};
  QueueHandle_t queue_{nullptr};
  portMUX_TYPE lost_mux_ = portMUX_INITIALIZER_UNLOCKED;
  uint32_t lost_{0};
};

}  // namespace usp_lcd_trace
