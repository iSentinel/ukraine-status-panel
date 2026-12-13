#pragma once
// Candidate-only observation. Normal task context; never invoked by ISR.
#include <atomic>
#include "memory-lvgl-espidf.h"
#include "terminal-report.h"

namespace usp_memory_window {
using usp_memory_terminal::End;
using usp_memory_terminal::Observation;
using usp_memory_admission::Reason;

class DiagnosticRuntime {
 public:
  // Called only at the normal LVGL loop boundary. Initial page changes
  // during setup are irrelevant to this future observation window.
  bool ready(const esphome::lvgl::LvglComponent *instance, size_t index) {
    if (xPortInIsrContext() || !instance) return false;
    if (instance_.load() == nullptr) {
      owner_.store(xTaskGetCurrentTaskHandle());
      tracker_.accept_page(index);
      instance_.store(instance);
    }
    if (!owned(instance)) {
      observation_.latch(End::InvalidOwner);
      return false;
    }
    if (finished_) return false;
    const auto now = esp_timer_get_time();
    if (now < 0 || (last_poll_ >= 0 && now < last_poll_)) {
      observation_.latch(End::InvalidClock);
      seal();
      return false;
    }
    if (now >= static_cast<int64_t>(Observation::kDeadline)) {
      observation_.poll(now, Reason::Paused);
      seal();
      return false;
    }
    if (now < static_cast<int64_t>(Observation::kStart) ||
        (last_poll_ >= 0 && now - last_poll_ < static_cast<int64_t>(Observation::kPoll)))
      return false;
    last_poll_ = now;
    seal();
    return !finished_;
  }

  void page(const esphome::lvgl::LvglComponent *instance, size_t index) {
    if (xPortInIsrContext() || instance_.load() == nullptr) return;
    if (!owned(instance)) {
      observation_.latch(End::InvalidOwner);
      return;
    }
    if (!finished_) tracker_.accept_page(index);
  }

  bool sample(const esphome::lvgl::LvglComponent &lvgl, Reason reason,
              TaskCapture &out) {
    if (xPortInIsrContext()) return false;
    if (!owned(&lvgl)) {
      observation_.latch(End::InvalidOwner);
      return false;
    }
    if (finished_) return false;
    if (!observation_.poll(esp_timer_get_time(), reason)) {
      seal();
      return false;
    }
    out = capture_lvgl(owner_.load(), tracker_, lvgl, 2000);
    if (!owned(&lvgl)) observation_.latch(End::InvalidOwner);
    observation_.complete(outcome(out));
    seal();
    return true;
  }

  const char *report(const esphome::lvgl::LvglComponent *instance) const {
    if (xPortInIsrContext()) return "OWNER_UNAVAILABLE";
    if (instance_.load() == nullptr) return "PENDING";
    if (!owned(instance)) return "OWNER_UNAVAILABLE";
    return finished_ ? report_ : "PENDING";
  }

 private:
  bool owned(const esphome::lvgl::LvglComponent *instance) const {
    return !xPortInIsrContext() && owner_.load() != nullptr &&
           xTaskGetCurrentTaskHandle() == owner_.load() &&
           instance_.load() == instance;
  }
  static End outcome(const TaskCapture &out) {
    if (out.admission != TaskAdmission::Admitted) return End::InvalidOwner;
    switch (out.result.status) {
      case CombinedStatus::Reviewable: return End::Running;
      case CombinedStatus::InvalidClock: return End::InvalidClock;
      case CombinedStatus::OverBudget: return End::OverBudget;
      case CombinedStatus::InvalidHeap: return End::InvalidHeap;
      case CombinedStatus::InvalidBudget: return End::Protocol;
      default: return End::InvalidContext;
    }
  }
  void seal() {
    if (finished_) return;
    const auto r = observation_.report();
    if (r.end == End::Running) return;
    if (!usp_memory_terminal::format_terminal(r, report_, sizeof(report_)))
      std::snprintf(report_, sizeof(report_), "INVALID_REPORT");
    finished_ = true;
  }
  std::atomic<TaskHandle_t> owner_{nullptr};
  std::atomic<const esphome::lvgl::LvglComponent *> instance_{nullptr};
  usp::LcdTaskSnapshot tracker_{};
  Observation observation_{};
  int64_t last_poll_{-1};
  char report_[usp_memory_terminal::kReportBytes]{};
  bool finished_{false};
};
}  // namespace usp_memory_window
