#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include "shelly_status465.h"
uint64_t fake_now=0;
uint64_t millis_64(){return fake_now;}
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
struct ShellyPro3EmClient {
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
    uint64_t config_epoch{0};
    uint64_t completed_ms{usp_shelly_status465::never};
    uint64_t last_success_ms{usp_shelly_status465::never};
    usp_shelly_status465::Reason reason{usp_shelly_status465::Reason::Waiting};
  };
  std::mutex config_mutex_,state_mutex_;
  Snapshot snapshot_{};
  uint64_t config_generation_=0;
  std::atomic<bool> refresh_requested_{false},update_pending_{false};
  void invalidate_locked_();
  void commit_(const Snapshot &,uint64_t);
  void change_config() {
    std::lock_guard<std::mutex> lock(config_mutex_);
    invalidate_locked_();
  }
};
void ShellyPro3EmClient::invalidate_locked_() {
  ++this->config_generation_;
  {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    this->snapshot_ = Snapshot{};
    this->snapshot_.config_epoch = this->config_generation_;
  }
  this->refresh_requested_.store(true, std::memory_order_release);
  this->update_pending_.store(true, std::memory_order_release);
}
void ShellyPro3EmClient::commit_(const Snapshot &next, uint64_t generation) {
  std::lock_guard<std::mutex> config_lock(this->config_mutex_);
  if (generation != this->config_generation_) return;
  {
    std::lock_guard<std::mutex> lock(this->state_mutex_);
    const uint64_t now = millis_64();
    const uint64_t observed = usp_shelly_status465::last_success(
        next.complete, this->snapshot_.last_success_ms, now);
    const uint32_t prior_sequence = this->snapshot_.sequence;
    const uint32_t prior_errors = this->snapshot_.errors;
    this->snapshot_ = next;
    this->snapshot_.config_epoch = generation;
    this->snapshot_.completed_ms = now;
    // Zero is reserved for "no completed attempt"; skip it on rollover.
    this->snapshot_.sequence = prior_sequence == UINT32_MAX ? 1 : prior_sequence + 1;
    this->snapshot_.errors = next.complete ? 0 :
        (prior_errors == UINT32_MAX ? UINT32_MAX : prior_errors + 1);
    this->snapshot_.last_success_ms = observed;
  }
  this->update_pending_.store(true, std::memory_order_release);
}
unsigned checks=0;
void check(bool ok,const char *name){
  if(!ok) throw std::runtime_error(name);
  ++checks; std::cout<<"PASS "<<name<<'\n';
}
int main(){
  using Reason=usp_shelly_status465::Reason;
  ShellyPro3EmClient c;
  using S=ShellyPro3EmClient::Snapshot;
  check(c.snapshot_.sequence==0 && c.snapshot_.completed_ms==usp_shelly_status465::never,"initial no attempt");
  c.change_config();
  check(c.snapshot_.config_epoch==1 && c.snapshot_.sequence==0,"configuration epoch");
  check(c.refresh_requested_.load() && c.update_pending_.load(),"invalidation signals");
  c.update_pending_=false;
  S on{};
  on.complete=true;on.reason=Reason::Ready;on.model_verified=true;
  on.channels[0].valid=true;on.channels[0].voltage=225;
  fake_now=100;
  c.commit_(on,0);
  check(c.snapshot_.sequence==0 && !c.update_pending_,"old generation ignored");
  c.commit_(on,1);
  check(c.snapshot_.sequence==1 && c.snapshot_.completed_ms==100,"first completion");
  check(c.snapshot_.config_epoch==1 && c.snapshot_.last_success_ms==100,"atomic success metadata");
  check(c.snapshot_.channels[0].voltage==225 && c.snapshot_.errors==0,"phase preserved");
  S fail{};fail.reason=Reason::NoResponse;
  fake_now=10100;c.commit_(fail,1);
  check(c.snapshot_.sequence==2 && c.snapshot_.completed_ms==10100,"failed attempt timestamp");
  check(c.snapshot_.last_success_ms==100 && c.snapshot_.errors==1,"last successful reading retained");
  check(!c.snapshot_.channels[0].valid,"no stale voltage after failure");
  fake_now=20100;c.commit_(fail,1);
  check(c.snapshot_.sequence==3 && c.snapshot_.errors==2,"failure counter");
  c.snapshot_.errors=UINT32_MAX;c.snapshot_.sequence=UINT32_MAX;
  fake_now=30100;c.commit_(fail,1);
  check(c.snapshot_.errors==UINT32_MAX,"saturating errors");
  check(c.snapshot_.sequence==1,"sequence rollover skips zero");
  fake_now=40100;c.commit_(on,1);
  check(c.snapshot_.last_success_ms==40100 && c.snapshot_.errors==0,"recovery");
  c.change_config();
  check(c.snapshot_.config_epoch==2 && c.snapshot_.sequence==0,"new generation reset");
  check(c.snapshot_.completed_ms==usp_shelly_status465::never &&
        c.snapshot_.last_success_ms==usp_shelly_status465::never,"timestamps reset");
  c.update_pending_=false;
  c.commit_(on,1);
  check(c.snapshot_.sequence==0 && !c.update_pending_,"late reply discarded");
  fake_now=50100;c.commit_(fail,2);
  check(c.snapshot_.config_epoch==2 && c.snapshot_.sequence==1 &&
        c.snapshot_.completed_ms==50100,"new generation failed completion");
  check(c.snapshot_.last_success_ms==usp_shelly_status465::never,"failure not success");
  std::cout<<"CHECKS="<<checks<<"\nSNAPSHOT_SIZE="<<sizeof(S)<<'\n';
}
