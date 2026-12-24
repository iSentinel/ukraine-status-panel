#pragma once

#include "esphome/core/automation.h"
#include "esphome/core/component.h"

#include "meter_finder.h"
#include "shelly_status465.h"

#include <array>
#include <atomic>
#include <cstdint>
#include <cmath>
#include <limits>
#include <mutex>
#include <string>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace esphome::usp_shelly_pro3em_edge {

struct EmPhase {
  bool valid{false};
  bool meter_error{false};
  bool warning{false};
  float voltage{NAN};
  float current{NAN};
  float act_power{NAN};
  float aprt_power{NAN};
  float pf{NAN};
  float freq{NAN};
};

class ShellyPro3EmClient : public Component {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;

  void set_refresh_interval(uint32_t value) { refresh_interval_ms_ = value; }
  void set_initial_delay(uint32_t value) { initial_delay_ms_ = value; }
  void set_connect_timeout(uint32_t value) { connect_timeout_ms_ = value; }
  void set_enabled(bool value);
  void set_host(const std::string &value);
  void set_port(uint16_t value);
  void set_password(const std::string &value);
  void request_refresh();
  /// Name of the meter, kept over a restart by the caller.
  void set_meter_name(const std::string &value);
  std::string meter_name() const;
  /// New address of the meter, given out once; empty when there is none.
  std::string take_found_host();

  Trigger<> *get_update_trigger() { return &update_trigger_; }

  bool enabled() const { return enabled_.load(std::memory_order_acquire); }
  bool configured() const;
  bool reachable() const;
  bool complete() const;
  bool auth_required() const;
  EmPhase channel(uint8_t index) const;
  int last_code() const;
  uint32_t last_duration_ms() const;
  uint32_t error_count() const;
  uint32_t sequence() const;
  std::string host() const;
  uint16_t port() const { return port_.load(std::memory_order_acquire); }

 public:
  struct Snapshot {
    bool reachable{false};
    bool complete{false};
    bool model_verified{false};
    bool auth_required{false};
    std::array<EmPhase, 3> channels{};
    int last_code{0};
    uint32_t duration_ms{0};
    uint32_t errors{0};
    uint32_t sequence{0};
    uint64_t last_success_ms{usp_shelly_status465::never};
    // The meter started because power came back, and when that was on the
    // panel's own clock (negative: before the panel itself started).
    bool started_by_power{false};
    int64_t started_ms{0};
    usp_shelly_status465::Reason reason{usp_shelly_status465::Reason::Waiting};
  };

  Snapshot snapshot() const;
  bool ui_sample_fresh() const;

 protected:
  struct Request {
    std::string host;
    std::string password;
    uint16_t port;
    uint64_t generation;
    bool enabled;
  };

  Request request_copy_() const;
  void invalidate_locked_();
  static void worker_entry(void *argument);
  void worker_loop();
  void perform_refresh_(bool scheduled);
  void read_start_(const Request &request, Snapshot *next);
  void find_meter_(const Request &request);
  bool fetch_rpc_(const Request &request, const char *method,
                  std::string *body, int *code,
                  uint32_t *duration_ms, bool *auth_required);
  std::string host_copy_() const;
  void commit_(const Snapshot &next, uint64_t generation);

  mutable std::mutex config_mutex_;
  mutable std::mutex state_mutex_;
  std::string host_;
  std::string password_;
  Snapshot snapshot_{};
  uint64_t config_generation_{0};
  std::string meter_name_;  // the next two are guarded by config_mutex_
  std::string found_host_;
  MeterFinder finder_;  // used only by the worker

  TaskHandle_t worker_task_{nullptr};
  std::atomic<bool> stop_worker_{false};
  std::atomic<bool> enabled_{false};
  std::atomic<bool> refresh_requested_{false};
  std::atomic<bool> update_pending_{false};
  std::atomic<bool> last_ui_fresh_{false};
  std::atomic<uint16_t> port_{80};

  uint32_t refresh_interval_ms_{10000};
  uint32_t initial_delay_ms_{8000};
  uint32_t connect_timeout_ms_{1800};
  uint32_t next_refresh_ms_{0};
  Trigger<> update_trigger_;
};

}  // namespace esphome::usp_shelly_pro3em_edge
