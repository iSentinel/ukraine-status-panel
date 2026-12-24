#pragma once
// Asks AI services for the remaining limits every half an hour. Works in a
// background task, so the screen never waits. Alerts and weather go first:
// requests use the shared HTTPS gate with the lowest priority. Without a
// key nothing is sent.

#include "ai_snapshot.h"

#include "esphome/core/automation.h"
#include "esphome/core/component.h"

#include <array>
#include <atomic>
#include <mutex>
#include <string>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace esphome::usp_ai_direct {

class AiDirectClient : public Component {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::LATE; }

  void set_refresh_interval(uint32_t value) { refresh_interval_ms_ = value; }
  void set_initial_delay(uint32_t value) { initial_delay_ms_ = value; }
  Trigger<> *get_update_trigger() { return &update_trigger_; }

  /** Set or clear a key. The key itself is never logged or shown. */
  void set_key(Provider provider, const std::string &key);
  Snapshot snapshot(Provider provider) const;

 protected:
  struct Slot {
    std::string key;
    uint32_t generation{0};  // Changes with the key, so late answers are dropped.
    uint64_t next_ms{0};
    Snapshot snapshot{};
  };
  struct Answer {
    bool gate_busy{false};
    int status{0};
    std::string body;
  };

  static void worker_entry(void *argument);
  void refresh_(Provider provider, uint64_t now);
  Answer request_(Provider provider, const std::string &key);
  void finish_(Provider provider, uint32_t generation, const Answer &answer);

  static constexpr uint32_t RETRY_MS = 15U * 60U * 1000U;
  static constexpr uint32_t GATE_BUSY_RETRY_MS = 60U * 1000U;

  mutable std::mutex mutex_;
  std::array<Slot, PROVIDERS> slots_{};
  TaskHandle_t worker_task_{nullptr};
  std::atomic<bool> update_pending_{false};
  uint32_t refresh_interval_ms_{30U * 60U * 1000U};
  uint32_t initial_delay_ms_{2U * 60U * 1000U};
  Trigger<> update_trigger_;
};

}  // namespace esphome::usp_ai_direct
