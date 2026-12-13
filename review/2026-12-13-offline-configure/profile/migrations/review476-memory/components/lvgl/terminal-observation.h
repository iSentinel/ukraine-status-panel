#pragma once
// Host-only state machine. Owner-task calls only; foreign faults use latch().
#if defined(ESP_PLATFORM)
#include "freertos/FreeRTOS.h"
#else
#include <atomic>
#endif
#include <cstdint>
#include "rgb-admission.h"
#include <type_traits>

namespace usp_memory_terminal {
enum class End : uint32_t {
  Running, Deadline, Complete, InvalidOwner, InvalidClock,
  InvalidContext, OverBudget, InvalidHeap, Protocol
};

using usp_memory_admission::Reason;
constexpr uint32_t kReasonCount = 8;

struct Report {
  End end{End::Running};
  uint32_t polls{}, busy{}, cooldown{}, attempts{}, successes{}, failures{};
  bool pending{};
  uint32_t reasons[kReasonCount]{};
};

// Tiny first-reason latch: no heap, LVGL, logging or callbacks under lock.
// ESP-IDF path is only for task or kernel-callable ISR contexts.
class FaultLatch {
 public:
  void set(uint32_t reason) {
#if defined(ESP_PLATFORM)
    portENTER_CRITICAL_SAFE(&mux_);
    if (value_ == 0) value_ = reason;
    portEXIT_CRITICAL_SAFE(&mux_);
#else
    uint32_t expected = 0;
    value_.compare_exchange_strong(expected, reason);
#endif
  }

  uint32_t get() {
#if defined(ESP_PLATFORM)
    portENTER_CRITICAL_SAFE(&mux_);
    const uint32_t value = value_;
    portEXIT_CRITICAL_SAFE(&mux_);
    return value;
#else
    return value_.load();
#endif
  }

 private:
#if defined(ESP_PLATFORM)
  portMUX_TYPE mux_ = portMUX_INITIALIZER_UNLOCKED;
  uint32_t value_{0};
#else
  std::atomic<uint32_t> value_{0};
#endif
};

class Observation {
 public:
  static constexpr uint64_t kStart = 60000000, kDeadline = 240000000;
  static constexpr uint64_t kPoll = 37000, kInterval = 15000000;
  static constexpr uint32_t kLimit = 8;
  static constexpr uint32_t kMaxPolls = (kDeadline-kStart+kPoll-1)/kPoll;

  // May be called from another task: only the first reason is retained.
  void latch(End why) {
    if (why == End::Running || why == End::Complete || why == End::Deadline)
      why = End::Protocol;
    fault_.set(static_cast<uint32_t>(why));
  }

  // Only the owner may mutate/read the report. No allocations or logging.
  bool poll(int64_t now, Reason reason) {
    if (terminal()) return false;
    if (now < 0 || (seen_ && now < last_)) {
      finish(End::InvalidClock);
      return false;
    }
    seen_ = true;
    last_ = now;
    if (static_cast<uint64_t>(now) >= kDeadline) {
      finish(report_.pending ? End::Protocol : End::Deadline);
      return false;
    }
    if (report_.pending) {
      finish(End::Protocol);
      return false;
    }
    if (static_cast<uint64_t>(now) < kStart ||
        (polled_ && static_cast<uint64_t>(now - last_poll_) < kPoll))
      return false;
    polled_ = true;
    last_poll_ = now;
    if (report_.polls >= kMaxPolls) {
      finish(End::Protocol);
      return false;
    }
    ++report_.polls;
    if (reason != Reason::Ready) {
      const auto code = static_cast<uint32_t>(reason);
      if (code > kReasonCount) {
        --report_.polls;
        finish(End::Protocol);
        return false;
      }
      ++report_.reasons[code - 1];
      ++report_.busy;
      return false;
    }
    if (report_.attempts && static_cast<uint64_t>(now - last_attempt_) < kInterval) {
      ++report_.cooldown;
      return false;
    }
    last_attempt_ = now;
    ++report_.attempts;
    report_.pending = true;
    return true;
  }

  void complete(End outcome) {
    if (report_.end != End::Running) return;
    if (!report_.pending) {
      finish(End::Protocol);
      return;
    }
    const auto fault = static_cast<End>(fault_.get());
    if (fault != End::Running) outcome = fault;
    report_.pending = false;
    if (outcome != End::Running) {
      ++report_.failures;
      finish(outcome == End::Complete || outcome == End::Deadline ? End::Protocol : outcome);
      return;
    }
    ++report_.successes;
    if (report_.attempts == kLimit) finish(End::Complete);
  }

  Report report() {
    terminal();
    return report_;
  }

 private:
  bool terminal() {
    if (report_.end != End::Running) return true;
    auto fault = static_cast<End>(fault_.get());
    if (fault != End::Running) finish(fault);
    return report_.end != End::Running;
  }
  void finish(End why) {
    if (report_.end != End::Running) return;
    if (report_.pending) {
      ++report_.failures;
      report_.pending = false;
    }
    report_.end = why;
  }

  FaultLatch fault_{};
  Report report_{};
  int64_t last_{}, last_poll_{}, last_attempt_{};
  bool seen_{}, polled_{};
};
static_assert(std::is_trivially_copyable<Report>::value);
}  // namespace usp_memory_terminal
