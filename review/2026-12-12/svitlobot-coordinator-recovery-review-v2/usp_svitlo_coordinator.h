#pragma once
#include "usp_svitlo_observation_adapter.h"
#include "usp_svitlo_delivery_gate.h"
namespace usp_svitlo_coordinator {
using usp_svitlo_power::Action;
using usp_svitlo_delivery::Result;
using usp_svitlo_delivery::Ticket;
using usp_svitlo_observation::Sample;
// Single-owner review. Call dispatch only after HTTPS lease is acquired.
struct Coordinator {
  usp_svitlo_observation::Adapter observation;
  usp_svitlo_delivery::Gate gate;
  Ticket uncertain{};
  uint32_t ambiguous_count=0;
  uint64_t generation=0, meter_epoch=0;
  uint8_t mask=0;
  bool configured=false, enabled=false, infer=false, blocked=false;
  bool configure(uint64_t gen,uint64_t meter,uint8_t phases,bool on,bool inference) {
    if (configured && gen<=generation) return false;
    // Keep existing ambiguity. Active ticket remains in the global gate.
    generation=gen; meter_epoch=meter; mask=phases;
    enabled=on; infer=inference; blocked=false; configured=true;
    observation={};
    observation.configure(meter,phases);
    gate.configure(gen);
    return true;
  }
  bool feed(const Sample &s,uint64_t now,bool lan,bool failure) {
    return configured && observation.feed(s,now,lan,failure);
  }
  void network_lost(uint64_t now) { observation.network_lost(now); }
  Action desired(uint64_t now,bool lan) const {
    if (!configured || blocked) return Action::None;
    const auto action=observation.policy.next(now,enabled,lan,infer);
    // Recovery heartbeat is allowed, but never repeat an uncertain OFF.
    if (uncertain.id && action!=Action::Ping) return Action::None;
    return action;
  }
  Ticket dispatch(uint64_t now,uint64_t gen,bool lan,bool https_lease) {
    if (!https_lease || gen!=generation) return {};
    const auto action=desired(now,lan);
    auto ticket=gate.begin(now,gen,action);
    if (ticket.id) observation.policy.start(now,action);
    return ticket;
  }
  Result finish(uint64_t id,uint64_t now,int code,bool transport_ok,uint64_t delay) {
    const Ticket active=gate.active;
    const auto result=gate.finish(id,now,code,transport_ok,delay);
    if (result==Result::Ignored) return result;
    const bool ambiguous=!transport_ok || code==202 || code==409 ||
                         code>=500 || code<=0 || (code>=300 && code<400);
    if (ambiguous) {
      if (!uncertain.id) uncertain=active;
      if (ambiguous_count<UINT32_MAX) ++ambiguous_count;
    }
    if (result!=Result::Stale) {
      observation.policy.finish(result==Result::Acknowledged,gate.not_before);
      if (transport_ok && code>=400 && code<500 && code!=429 && code!=409) blocked=true;
    }
    return result;
  }
  // External trusted reconciliation must prove the specific operation is final.
  // A plain channel status snapshot is insufficient evidence of finality.
  bool reconcile(uint64_t id,uint64_t epoch,bool terminal,bool delivered) {
    if (!id || id!=uncertain.id || epoch!=uncertain.epoch ||
        ambiguous_count!=1 || !terminal || gate.active.id) return false;
    // Do not reinterpret an older operation as the latest delivered state.
    if (epoch==generation && delivered && gate.next_id==id+1)
      observation.policy.off_acked=uncertain.action==Action::PingOff;
    uncertain={};
    ambiguous_count=0;
    return true;
  }
};
} // namespace usp_svitlo_coordinator
