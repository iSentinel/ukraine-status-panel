#pragma once
// Downloads fuel prices of the selected region from Minfin a few times a
// day and keeps the last good table for the screen.
//
// Work is done in a small background task, so the screen never waits for
// the network. HTTPS requests go through the shared gate
// (usp_weather/network_gate.h) with the lowest priority, so alerts and
// weather always come first.

#include "fuel_table.h"

#include "esphome/core/automation.h"
#include "esphome/core/component.h"

#include <atomic>
#include <cstdint>
#include <mutex>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace esphome::usp_fuel {

class FuelClient : public Component {
 public:
  // Everything the screen needs, copied in one piece.
  struct Snapshot {
    bool valid{false};      // A table was read at least once.
    bool fetch_ok{false};   // The last attempt worked.
    bool supported{true};   // Minfin has a page for this region.
    uint16_t region_id{0};  // Region the table belongs to.
    uint32_t received_ms{0};
    FuelTable current{};
    FuelTable previous{};   // Table of the previous date, for changes.
    bool has_previous{false};
  };

  void setup() override;
  void loop() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::LATE; }

  void set_refresh_interval(uint32_t value) { refresh_interval_ms_ = value; }
  void set_initial_delay(uint32_t value) { initial_delay_ms_ = value; }
  Trigger<> *get_update_trigger() { return &update_trigger_; }

  // Choose the region (panel region id). A new region clears the table
  // and downloads the new one soon.
  void set_region(uint16_t region_id);
  void request_refresh();
  Snapshot snapshot() const;

 protected:
  static void worker_entry(void *argument);
  void worker_loop();
  void process_request_();
  // Result of one download attempt.
  enum class Fetch : uint8_t { OK, FAILED, GATE_BUSY, NO_PAGE };
  Fetch fetch_(uint16_t region_id, FuelTable *table);
  void store_(uint16_t region_id, const FuelTable &table);
  void schedule_(uint32_t delay_ms);

  // Wait this long after a failed attempt before trying again.
  static constexpr uint32_t RETRY_MS = 15U * 60U * 1000U;
  // Try again soon when the HTTPS gate was busy with other requests.
  static constexpr uint32_t GATE_BUSY_RETRY_MS = 60U * 1000U;
  // On a slow line alerts may stop every try; then wait longer.
  static constexpr uint8_t MAX_INTERRUPTIONS = 5;
  uint8_t interruptions_{0};

  mutable std::mutex state_mutex_;
  Snapshot snapshot_{};
  TaskHandle_t worker_task_{nullptr};
  std::atomic<uint16_t> region_id_{0};
  std::atomic<bool> refresh_requested_{false};
  std::atomic<bool> update_pending_{false};
  std::atomic<uint32_t> next_refresh_ms_{0};
  uint32_t refresh_interval_ms_{4U * 60U * 60U * 1000U};
  uint32_t initial_delay_ms_{90U * 1000U};
  Trigger<> update_trigger_;
};

}  // namespace esphome::usp_fuel
