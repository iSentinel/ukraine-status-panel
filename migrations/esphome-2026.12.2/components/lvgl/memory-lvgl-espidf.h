#pragma once
// Isolated target adapter. Caller owns the tracker and supplies actual
// LVGL task identity at setup, not at diagnostic call time.
#include "memory-task-gate.h"
#include "heap-scope-espidf.h"
#include "lvgl_esphome.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace usp_memory_window {
struct TargetTask {
  TaskHandle_t owner{};
  bool in_isr() const { return xPortInIsrContext(); }
  bool is_owner() const {
    return owner != nullptr && xTaskGetCurrentTaskHandle() == owner;
  }
};

inline TaskCapture capture_lvgl(
    TaskHandle_t owner, const usp::LcdTaskSnapshot &tracker,
    const esphome::lvgl::LvglComponent &lvgl, uint64_t budget_us) {
  TargetTask task{owner};
  auto page = [&tracker]() { return page_gate(tracker); };
  auto context = [&tracker, &lvgl]() -> Context {
    return {tracker.epoch(), lvgl.get_rgb_late_frame_confirmations(),
            lvgl.get_rgb_hard_restart_attempts()};
  };
  usp_heap_scope::Provider<decltype(context)> provider{{context}};
  return capture_on_owner(task, provider, page, budget_us);
}
}  // namespace usp_memory_window
