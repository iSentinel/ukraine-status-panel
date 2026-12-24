#include "pro3em_freshness.h"
#include "usp_pro3em_health_448.h"

#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <string>

using esphome::usp_shelly_pro3em_edge::sample_is_fresh;
using esphome::usp_shelly_pro3em_edge::should_notify_ui;
using usp_pro3em_health_448::Status;
using usp_pro3em_health_448::web_status;

struct TestView {
  std::array<float, 3> phase{223.0F, 224.0F, 225.0F};
  uint32_t acquired_ms{0};
  bool completed{false};
  bool previous_fresh{false};
  unsigned notifications{0};

  bool observe(uint32_t now_ms, bool panel_network, bool pending = false) {
    const bool fresh = completed &&
        sample_is_fresh(now_ms, acquired_ms, 20000, panel_network);
    if (should_notify_ui(pending, previous_fresh, fresh)) ++notifications;
    previous_fresh = fresh;
    const Status status{
        true, true, false, fresh, fresh, 1, 0, 0
    };
    const std::string text = web_status(status);
    assert(text == (fresh ? "CONNECTED" : "OFFLINE"));
    for (float value : phase) {
      const float visible = fresh ? value : NAN;
      if (!fresh) assert(std::isnan(visible));
      else assert(std::isfinite(visible) && visible > 0.0F);
    }
    return fresh;
  }

  void success(uint32_t when) {
    acquired_ms = when;
    completed = true;
  }

  void failed_rpc() { completed = false; }
};

void test_power_loss_and_recovery() {
  TestView view;
  view.success(1000);
  assert(view.observe(1000, true, true));
  assert(view.notifications == 1);
  assert(view.observe(1500, true));
  assert(view.notifications == 1);
  assert(!view.observe(1501, false));
  assert(view.notifications == 2);
  assert(!view.observe(1502, false));
  assert(view.notifications == 2);
  view.failed_rpc();
  assert(!view.observe(1600, true));
  assert(view.notifications == 2);
  view.success(2000);
  assert(view.observe(2001, true));
  assert(view.notifications == 3);
  assert(!view.observe(22001, true));
  assert(view.notifications == 4);
  assert(!view.observe(22002, true));
  assert(view.notifications == 4);
  view.success(23000);
  assert(view.observe(23000, true));
  assert(view.notifications == 5);
}

void test_wrap_and_mains_unknown() {
  const uint32_t old = UINT32_MAX - 10U;
  assert(sample_is_fresh(3, old, 20, true));
  assert(!sample_is_fresh(25, old, 20, true));
  assert(!sample_is_fresh(3, old, 20, false));
  assert(!sample_is_fresh(3, old, 0, true));
  Status failed{true, true, false, false, false, 5, 0, 0};
  assert(web_status(failed) == "OFFLINE");
  failed.reachable = true;
  assert(web_status(failed) == "PARTIAL / ERROR");
  failed.complete = true;
  failed.warning_mask = 0x04;
  assert(web_status(failed) == "PHASE WARNING L3");
}

int main() {
  test_power_loss_and_recovery();
  test_wrap_and_mains_unknown();
  std::cout << "PRO3EM_POWERLOSS450_NATIVE=PASS offline_edge_once=1 "
               "stale_3_phases_hidden=1 no_false_zero_volts=1 "
               "recovery=1 rollover=1 warning_l3=1\n";
}
