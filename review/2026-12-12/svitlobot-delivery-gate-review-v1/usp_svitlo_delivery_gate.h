#pragma once
#include <cstdint>
#include "usp_svitlo_power_policy.h"

namespace usp_svitlo_delivery {
using usp_svitlo_power::Action;
enum class Result : uint8_t { Ignored, Acknowledged, Pending, Failed, Stale };
struct Ticket {
  uint64_t id=0, epoch=0;
  Action action=Action::None;
};
inline uint64_t deadline(uint64_t now,uint64_t delay) {
  return delay>UINT64_MAX-now ? UINT64_MAX : now+delay;
}
// Single owner. This gate lives outside resettable meter policy state.
struct Gate {
  static constexpr uint64_t interval_ms=60000;
  uint64_t epoch=0, next_id=1, not_before=0, last_start=0;
  Ticket active;
  bool started=false, initialized=false;
  void configure(uint64_t new_epoch) {
    if (!initialized || new_epoch>epoch) {
      epoch=new_epoch; initialized=true;
    }
    // Never reset active ticket or global cooldown.
  }
  Ticket begin(uint64_t now,uint64_t wanted_epoch,Action action) {
    if (!initialized || wanted_epoch!=epoch || action==Action::None ||
        active.id || !next_id || now<not_before ||
        (started && (now<last_start || now-last_start<interval_ms)))
      return {};
    active={next_id++,epoch,action};
    last_start=now; started=true;
    return active;
  }
  Result finish(uint64_t id,uint64_t now,int status,bool transport_ok,
                uint64_t retry_delay_ms) {
    if (!id || id!=active.id || now<last_start) return Result::Ignored;
    const bool current=active.epoch==epoch;
    active={};
    if (status==429 && retry_delay_ms<interval_ms)
      retry_delay_ms=interval_ms;
    if (retry_delay_ms) {
      const auto until=deadline(now,retry_delay_ms);
      if (until>not_before) not_before=until;
    }
    if (!current) return Result::Stale;
    if (!transport_ok) return Result::Failed;
    if (status==200) return Result::Acknowledged;
    if (status==202) return Result::Pending;
    return Result::Failed;
  }
};
} // namespace usp_svitlo_delivery
