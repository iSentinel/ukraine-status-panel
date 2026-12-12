#pragma once
#include <cstdint>
namespace usp_svitlo_power {
enum class Reading : uint8_t { Unknown, On, Off, Unreachable };
enum class Action : uint8_t { None, Ping, PingOff };
// Single-owner model. Reset on endpoint or mode changes.
struct Policy {
  static constexpr uint64_t loss_ms=60000, interval_ms=60000, fresh_ms=15000;
  uint64_t since=0, observed=0, attempted=0, cooldown=0;
  Reading reading=Reading::Unknown;
  Action inflight=Action::None;
  bool seen_on=false, attempted_once=false, off_acked=false, observed_once=false;
  void observe(uint64_t now, Reading value, bool lan_ok) {
    if (!lan_ok) value=Reading::Unknown;
    if (!observed_once || now<observed || now-observed>fresh_ms ||
        value!=reading) since=now;
    reading=value;
    observed=now;
    observed_once=true;
    if (value==Reading::On) seen_on=true;
  }
  Action next(uint64_t now, bool enabled, bool lan_ok, bool assume_offline) const {
    if (!enabled || !lan_ok || !observed_once || inflight!=Action::None ||
        now<observed || now<since || now<cooldown || now-observed>fresh_ms)
      return Action::None;
    if (attempted_once && (now<attempted || now-attempted<interval_ms))
      return Action::None;
    if (reading==Reading::On) return Action::Ping;
    const bool inferred=reading==Reading::Unreachable && assume_offline && seen_on;
    if ((reading==Reading::Off || inferred) && now-since>=loss_ms && !off_acked)
      return Action::PingOff;
    return Action::None;
  }
  void start(uint64_t now, Action action) {
    if (action==Action::None || inflight!=Action::None) return;
    attempted=now;
    attempted_once=true;
    inflight=action;
  }
  void finish(bool acknowledged, uint64_t retry_deadline) {
    if (inflight==Action::None) return;
    if (acknowledged) off_acked=inflight==Action::PingOff;
    if (retry_deadline>cooldown) cooldown=retry_deadline;
    inflight=Action::None;
  }
};
}  // namespace usp_svitlo_power
