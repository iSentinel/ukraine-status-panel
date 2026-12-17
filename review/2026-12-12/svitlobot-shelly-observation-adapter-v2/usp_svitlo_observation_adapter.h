#pragma once
#include <array>
#include <cmath>
#include <cstdint>
#include "usp_svitlo_power_policy.h"
#include "shelly_status465.h"

namespace usp_svitlo_observation {
using usp_svitlo_power::Reading;
using usp_shelly_status465::Reason;
struct Phase {
  float voltage;
  bool valid;
  bool meter_error;
};
// Proposed worker result contract, not yet present in the production snapshot.
struct Sample {
  uint64_t epoch;
  uint64_t completed_ms;
  uint32_t sequence;
  Reason reason;
  bool model_verified;
  bool auth_required;
  bool enabled;
  bool configured;
  std::array<Phase,3> phases;
};
inline Reading classify(const Sample &s, uint8_t mask, bool lan_ok,
                        bool verified_transport_failure) {
  if (!lan_ok || !s.enabled || !s.configured || s.auth_required ||
      mask==0 || (mask & ~7U)!=0) return Reading::Unknown;
  if (s.reason==Reason::NoResponse)
    return verified_transport_failure ? Reading::Unreachable : Reading::Unknown;
  if (s.reason!=Reason::Ready || !s.model_verified) return Reading::Unknown;
  bool all_off=true;
  bool any_on=false;
  for (unsigned i=0;i<3;++i) {
    if (!(mask & (1U<<i))) continue;
    const auto &p=s.phases[i];
    if (!p.valid || p.meter_error || !std::isfinite(p.voltage) ||
        p.voltage<0 || p.voltage>300) {
      all_off=false;
      continue;
    }
    // Provisional thresholds; hysteresis band is UNKNOWN, not an outage.
    if (p.voltage>=100) any_on=true;
    if (p.voltage>50) all_off=false;
  }
  if (any_on) return Reading::On;
  return all_off ? Reading::Off : Reading::Unknown;
}
struct Adapter {
  usp_svitlo_power::Policy policy;
  uint64_t epoch=0, last_completed=0;
  uint32_t sequence=0;
  uint8_t mask=0;
  bool initialized=false, seen=false;
  // Single owner; caller must not deliver samples from an old config epoch.
  void configure(uint64_t new_epoch,uint8_t new_mask) {
    if (!initialized || new_epoch!=epoch || new_mask!=mask) {
      policy={}; epoch=new_epoch; mask=new_mask; seen=false;
      initialized=true; last_completed=0; sequence=0;
    }
  }
  bool feed(const Sample &s,uint64_t now,bool lan_ok,bool transport_failure) {
    if (!initialized || s.epoch!=epoch || s.sequence==0 ||
        s.completed_ms>now || now-s.completed_ms>policy.fresh_ms)
      return false;
    if (seen) {
      // Serial-number arithmetic: reject duplicates, old and ambiguous half-range.
      const uint32_t delta = s.sequence - sequence;
      if (delta == 0 || delta >= 0x80000000U ||
          s.completed_ms <= last_completed) return false;
      // Missing publications cannot prove continuous loss.
      const uint32_t expected = sequence == UINT32_MAX ? 1 : sequence + 1;
      if (s.sequence != expected)
        policy.observe(s.completed_ms, Reading::Unknown, false);
    }
    seen=true; sequence=s.sequence; last_completed=s.completed_ms;
    policy.observe(s.completed_ms,classify(s,mask,lan_ok,transport_failure),lan_ok);
    return true;
  }
  void network_lost(uint64_t now) { policy.observe(now,Reading::Unknown,false); }
};
} // namespace usp_svitlo_observation
