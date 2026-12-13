#pragma once

#include "esphome/components/time/real_time_clock.h"
#include "esphome/core/automation.h"
#include "esphome/core/component.h"
#include "region_temperature_model.h"

#include <atomic>
#include <cstdint>
#include <mutex>
#include <string>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace esphome::usp_region_temperature {

class RegionTemperatureClient : public Component {
 public:
  struct Snapshot {
    bool valid{false};
    bool fetch_ok{false};
    bool stale{true};
    uint16_t region_id{0};
    float temperature_c{0.0F};
    uint32_t sample_epoch{0};
    uint32_t received_ms{0};
    uint32_t sequence{0};
  };

  void setup() override;
  void loop() override;
  void dump_config() override;
  void set_time_source(time::RealTimeClock *value) { time_source_ = value; }
  void set_refresh_interval(uint32_t value) { refresh_interval_ms_ = value; }
  void set_stale_after(uint32_t value) { stale_after_ms_ = value; }
  void set_initial_delay(uint32_t value) { initial_delay_ms_ = value; }
  Trigger<> *get_update_trigger() { return &update_trigger_; }
  bool set_region(uint16_t region_id);
  void request_refresh();
  Snapshot snapshot() const;

 protected:
  struct Request {
    uint16_t region_id{0};
    uint64_t generation{0};
  };

  static void worker_entry(void *argument);
  void worker_loop();
  void process_request();
  Request request_copy_() const;
  bool fetch_json_(const std::string &url, char *body, size_t capacity,
                   size_t *length);
  bool parse_response_(const char *body, size_t length, Snapshot *next) const;
  bool publish_(const Request &request, Snapshot next);
  void mark_fetch_failed_(const Request &request);
  std::string build_url_(const ReferencePoint &point) const;
  bool is_stale_(const Snapshot &snapshot) const;
  uint32_t worker_free_stack_bytes_() const;

  time::RealTimeClock *time_source_{nullptr};
  mutable std::mutex request_mutex_;
  uint16_t selected_region_id_{0};
  uint64_t request_generation_{0};
  mutable std::mutex state_mutex_;
  Snapshot snapshot_{};
  std::atomic<bool> refresh_requested_{false};
  std::atomic<bool> update_pending_{false};
  std::atomic<bool> stop_worker_{false};
  TaskHandle_t worker_task_{nullptr};
  Trigger<> update_trigger_;
  uint32_t refresh_interval_ms_{900000};
  uint32_t stale_after_ms_{2700000};
  uint32_t initial_delay_ms_{28000};
  uint32_t next_refresh_ms_{0};
  bool last_stale_state_{true};
};

}  // namespace esphome::usp_region_temperature
