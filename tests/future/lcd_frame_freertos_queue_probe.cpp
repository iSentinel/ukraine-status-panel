// Future-only ESP32-S3 ISR-to-task transport syntax probe.
// NOT part of the installed firmware. No physical ISR review performed.
#include <cstdint>
#include "esp_attr.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

namespace usp_lcd_future {

struct FrameIrqEvent {
  uint32_t frame_id;
  uint32_t tick_ms;
  uint8_t kind;
};

class StaticFrameQueue {
 public:
  static constexpr UBaseType_t CAPACITY = 64;

  bool init_from_task() {
    // Must be initialized in a task BEFORE registering the RGB ISR.
    if (queue_ != nullptr) return false;
    queue_ = xQueueCreateStatic(CAPACITY, sizeof(FrameIrqEvent),
                                storage_, &queue_control_);
    return queue_ != nullptr;
  }

  IRAM_ATTR bool send_from_isr(const FrameIrqEvent &event,
                              BaseType_t *higher_priority_woken) {
    if (queue_ == nullptr || higher_priority_woken == nullptr)
      return false;
    // Nonblocking, supported ISR API; IRAM placement not verified here.
    return xQueueSendFromISR(
               queue_, &event, higher_priority_woken) == pdTRUE;
  }

  bool receive_from_task(FrameIrqEvent &out) {
    return queue_ != nullptr &&
           xQueueReceive(queue_, &out, 0) == pdTRUE;
  }

 private:
  StaticQueue_t queue_control_{};
  alignas(FrameIrqEvent)
      uint8_t storage_[CAPACITY * sizeof(FrameIrqEvent)]{};
  QueueHandle_t queue_{nullptr};
};

}  // namespace usp_lcd_future

// A permanent test object avoids accidental stack-backed queue storage.
static usp_lcd_future::StaticFrameQueue fixture_queue;

extern "C" __attribute__((used)) bool fixture_init_task() {
  return fixture_queue.init_from_task();
}

extern "C" IRAM_ATTR __attribute__((used))
bool fixture_frame_isr(BaseType_t *woken) {
  const usp_lcd_future::FrameIrqEvent event{1, 42, 1};
  return fixture_queue.send_from_isr(event, woken);
}

extern "C" __attribute__((used)) bool fixture_receive_task() {
  usp_lcd_future::FrameIrqEvent event{};
  return fixture_queue.receive_from_task(event);
}
