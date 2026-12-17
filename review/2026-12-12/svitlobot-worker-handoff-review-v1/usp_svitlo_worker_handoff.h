#pragma once
#include <mutex>
#include "usp_svitlo_coordinator.h"
namespace usp_svitlo_handoff {
using usp_svitlo_coordinator::Coordinator;
using usp_svitlo_coordinator::Result;
using usp_svitlo_coordinator::Ticket;
using usp_svitlo_coordinator::Sample;
// No network calls or callbacks under this mutex.
class Handoff {
 public:
  bool configure(uint64_t now,uint64_t generation,uint64_t meter,
                 uint8_t mask,bool enabled,bool infer) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (now<clock_ || !core_.configure(generation,meter,mask,enabled,infer))
      return false;
    clock_=now;
    barrier_=now;
    has_barrier_=true;
    return true;
  }
  bool feed(const Sample &s,uint64_t now,bool lan,bool failure) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (now<clock_) return false;
    clock_=now;
    if (!lan) {
      invalidate_(now);
      return false;
    }
    if (has_barrier_ && s.completed_ms<=barrier_) return false;
    return core_.feed(s,now,true,failure);
  }
  bool network_lost(uint64_t now) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (now<clock_) return false;
    clock_=now;
    invalidate_(now);
    return true;
  }
  Ticket dispatch(uint64_t now,uint64_t generation,bool lan,bool lease) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (now<clock_) return {};
    clock_=now;
    if (!lan) { invalidate_(now); return {}; }
    return core_.dispatch(now,generation,true,lease);
  }
  Result finish(uint64_t id,uint64_t now,int code,bool ok,uint64_t delay) {
    std::lock_guard<std::mutex> lock(mutex_);
    // A worker reply may have been timestamped before another producer entered
    // the lock. Use the latest admitted time as a conservative cooldown base.
    if (now<clock_) now=clock_;
    clock_=now;
    return core_.finish(id,now,code,ok,delay);
  }
  uint32_t ambiguous_count() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return core_.ambiguous_count;
  }
 private:
  void invalidate_(uint64_t now) {
    barrier_=now;
    has_barrier_=true;
    core_.network_lost(now);
  }
  mutable std::mutex mutex_;
  Coordinator core_{};
  uint64_t clock_=0,barrier_=0;
  bool has_barrier_=false;
};
} // namespace usp_svitlo_handoff
