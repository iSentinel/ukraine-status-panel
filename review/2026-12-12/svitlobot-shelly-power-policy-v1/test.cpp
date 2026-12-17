#include "usp_svitlo_power_policy.h"
#include <iostream>
#include <stdexcept>
using namespace usp_svitlo_power;
unsigned checks=0;
void check(bool ok,const char* name) {
  if(!ok) throw std::runtime_error(name);
  ++checks;
  std::cout<<"PASS "<<name<<'\n';
}
void feed(Policy &p,uint64_t from,uint64_t to,Reading value) {
  for(auto t=from;t<=to;t+=1000) p.observe(t,value,true);
}
int main(){
  Policy p;
  check(p.next(0,true,true,true)==Action::None,"unknown boot");
  feed(p,0,60000,Reading::Unreachable);
  check(p.next(60000,true,true,true)==Action::None,"no inferred off before on");
  p.observe(61000,Reading::On,true);
  check(p.next(61000,true,true,true)==Action::Ping,"confirmed on");
  check(p.next(61000,false,true,true)==Action::None,"disabled");
  check(p.next(61000,true,false,true)==Action::None,"no network");
  p.start(61000,Action::Ping);
  check(p.next(61000,true,true,true)==Action::None,"one inflight");
  p.finish(true,0);
  feed(p,62000,121000,Reading::Unreachable);
  check(p.next(121999,true,true,true)==Action::None,"loss under 60s");
  p.observe(122000,Reading::Unreachable,true);
  check(p.next(122000,true,true,false)==Action::None,"inference opt-in");
  check(p.next(122000,true,true,true)==Action::PingOff,"loss threshold");
  p.start(122000,Action::PingOff); p.finish(true,0);
  feed(p,123000,182000,Reading::Unreachable);
  check(p.next(182000,true,true,true)==Action::None,"off acknowledged no repeats");
  p.observe(183000,Reading::On,true);
  check(p.next(183000,true,true,true)==Action::Ping,"restoration");
  p.start(183000,Action::Ping); p.finish(true,0);
  feed(p,184000,244000,Reading::Off);
  check(p.next(244000,true,true,false)==Action::PingOff,"measured off");
  p.start(244000,Action::PingOff); p.finish(false,400000);
  feed(p,245000,304000,Reading::Off);
  check(p.next(304000,true,true,true)==Action::None,"retry cooldown");
  feed(p,305000,400000,Reading::Off);
  check(p.next(400000,true,true,true)==Action::PingOff,"retry due");
  p.observe(400001,Reading::On,true);
  check(p.next(400001,true,true,true)==Action::Ping,"no stale queued off");
  check(p.next(416000,true,true,true)==Action::None,"stale sample");
  p.observe(417000,Reading::Unreachable,false);
  check(p.next(417000,true,true,true)==Action::None,"lan loss unknown");
  feed(p,418000,477000,Reading::Unreachable);
  check(p.next(477999,true,true,true)==Action::None,"fresh debounce after lan loss");
  p.observe(478000,Reading::Unknown,true);
  check(p.next(478000,true,true,true)==Action::None,"auth or meter fault unknown");
  p.observe(480000,Reading::On,true);
  p.start(480000,Action::Ping); p.finish(true,0);
  p.observe(481000,Reading::On,true);
  check(p.next(481000,true,true,true)==Action::None,"rate cap");
  p.observe(540000,Reading::On,true);
  check(p.next(540000,true,true,true)==Action::Ping,"heartbeat period");
  check(p.next(539999,true,true,true)==Action::None,"clock regression");
  Policy boot;
  feed(boot,0,60000,Reading::Off);
  check(boot.next(60000,true,true,false)==Action::PingOff,"measured off at boot");
  Policy gap;
  gap.observe(0,Reading::On,true);
  gap.observe(1000,Reading::Unreachable,true);
  gap.observe(61000,Reading::Unreachable,true);
  check(gap.next(61000,true,true,true)==Action::None,"poll gap resets debounce");
  feed(gap,62000,121000,Reading::Unreachable);
  check(gap.next(121000,true,true,true)==Action::PingOff,"continuous failures after gap");
  std::cout<<"CHECKS="<<checks<<"\nPOLICY_SIZE="<<sizeof(Policy)<<'\n';
}
