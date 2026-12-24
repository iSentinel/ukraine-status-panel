#include "neptun_freshness_policy.h"
#include <array>
#include <cassert>
#include <cstdio>
using namespace esphome::usp_neptun;
struct Snapshot {
  bool valid{true};
  uint32_t threat_server_epoch{0};
  uint16_t threat_point_count{0};
  std::array<ThreatPoint, THREAT_POINT_CAPACITY> threat_points{};
  uint8_t alert_level{2};
};
int main() {
  const uint32_t now = 1794940000U;
  assert(threat_source_acceptable(now, now - 1U, 0));
  assert(threat_source_acceptable(now, now - 300U, 0));
  assert(!threat_source_acceptable(now, now - 301U, 0));
  assert(threat_source_acceptable(now, now + 90U, 0));
  assert(!threat_source_acceptable(now, now + 91U, 0));
  assert(!threat_source_acceptable(0, now, 0));
  assert(!threat_source_acceptable(now, 0, 0));
  assert(!threat_source_acceptable(now, now - 10U, now - 9U));
  assert(threat_source_acceptable(now, now - 10U, now - 10U));
  Snapshot s;
  s.threat_server_epoch = now - 120U;
  s.threat_point_count = 2;
  s.threat_points[0].updated_epoch = now - 1199U;
  s.threat_points[1].updated_epoch = now - 1201U;
  filter_threat_snapshot(s, now);
  assert(s.valid && s.threat_point_count == 1);
  assert(s.threat_points[0].updated_epoch == now - 1199U);
  assert(s.threat_points[1].updated_epoch == 0);
  assert(s.alert_level == 2);  // Long-running regional alert remains.
  filter_threat_snapshot(s, now + 6U);
  assert(s.valid && s.threat_point_count == 0);
  s.valid = true;
  filter_threat_snapshot(s, now + 181U);
  assert(!s.valid && s.alert_level == 2);
  s.valid = true;
  filter_threat_snapshot(s, 0);
  assert(!s.valid && s.threat_point_count == 0 && s.alert_level == 2);
  std::puts("R433_NEPTUN_FRESHNESS=PASS source_age future_skew replay clock_loss points_elapsed regional_alert_preserved");
}
