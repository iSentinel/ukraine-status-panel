#include "neptun_freshness_policy.h"

#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>

using namespace esphome::usp_neptun;

struct Sample {
  bool valid{true};
  uint32_t threat_server_epoch{0};
  uint16_t threat_point_count{0};
  std::array<ThreatPoint, THREAT_POINT_CAPACITY> threat_points{};
  uint8_t alert_level{2};
};

void source_age_matrix() {
  const uint32_t now = 1795080000U;
  for (uint32_t age = 0; age <= 1200; ++age) {
    const bool actual = threat_source_acceptable(now, now - age, 0);
    assert(actual == (age <= 300U));
  }
  for (uint32_t future = 0; future <= 200; ++future) {
    const bool actual = threat_source_acceptable(now, now + future, 0);
    assert(actual == (future <= 90U));
  }
  assert(!threat_source_acceptable(THREAT_TRUSTED_CLOCK_MIN - 1, now, 0));
  assert(!threat_source_acceptable(now, 0, 0));
  std::puts("R43303_SOURCE_AGE=PASS age1201 future201 clock_loss");
}

void replay_and_clock() {
  const uint32_t now = 1795080000U;
  const uint32_t source = now - 5U;
  for (uint32_t ahead = 0; ahead <= 100; ++ahead) {
    const bool accepted = threat_source_acceptable(now, source, source + ahead);
    assert(accepted == (ahead == 0));
  }
  const auto accepted = threat_source_acceptable(now - 50U, now, now - 1U);
  assert(accepted);
  const auto rejected = threat_source_acceptable(now - 100U, now, now - 1U);
  assert(!rejected);
  assert(threat_source_acceptable(now, source, source - 1U));
  std::puts("R43303_REPLAY_CLOCK=PASS replay101 skew90");
}

void independent_point_aging() {
  const uint32_t now = 1795080000U;
  Sample data;
  data.threat_server_epoch = now - 1U;
  data.threat_point_count = 3;
  data.threat_points[0].updated_epoch = now - 1199U;
  data.threat_points[1].updated_epoch = now - 1200U;
  data.threat_points[2].updated_epoch = now - 1201U;
  filter_threat_snapshot(data, now);
  assert(data.valid && data.threat_point_count == 2);
  assert(data.alert_level == 2);
  data.valid = true;
  filter_threat_snapshot(data, now + 1U);
  assert(data.valid && data.threat_point_count == 1);
  data.valid = true;
  filter_threat_snapshot(data, now + 301U);
  assert(!data.valid && data.threat_point_count == 0);
  assert(data.alert_level == 2);
  std::puts("R43303_POSITION_AGE=PASS independent_ttl preserved_regional");
}

int main() {
  source_age_matrix();
  replay_and_clock();
  independent_point_aging();
  std::puts("R43303_NEPTUN_FRESHNESS453=PASS age1201 future201 "
            "replay101 point_ttl_boundary");
}
