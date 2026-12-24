#pragma once
// Host-testable admission gate. The owner task must be bound independently.
#include "memory-window-combined.h"

namespace usp_memory_window {
enum class TaskAdmission { Denied, Admitted };
struct TaskCapture {
  TaskAdmission admission{TaskAdmission::Denied};
  Combined result{};
};

template <typename TaskReader, typename Provider, typename PageReader>
TaskCapture capture_on_owner(TaskReader &task, Provider &provider,
                             PageReader &page, uint64_t budget_us) {
  // Never read the LVGL context or heap from ISR or a foreign task.
  if (task.in_isr() || !task.is_owner())
    return {};
  return {TaskAdmission::Admitted,
          capture_checked(provider, page, budget_us)};
}
}  // namespace usp_memory_window
