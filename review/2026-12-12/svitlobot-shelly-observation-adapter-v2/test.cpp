#include "usp_svitlo_observation_adapter.h"
#include <iostream>
#include <stdexcept>
using namespace usp_svitlo_observation;
using usp_svitlo_power::Action;
unsigned checks=0;
void check(bool ok,const char *name) {
  if(!ok) throw std::runtime_error(name);
  ++checks; std::cout<<"PASS "<<name<<'\n';
}
Sample good(uint64_t t,uint32_t seq) {
  return {1,t,seq,Reason::Ready,true,false,true,true,
          {{{220,true,false},{0,true,false},{NAN,false,false}}}};
}
int main(){
  auto s=good(0,1);
  check(classify(s,1,true,false)==Reading::On,"selected live L1");
  check(classify(s,2,true,false)==Reading::Off,"selected dead L2");
  check(classify(s,4,true,false)==Reading::Unknown,"missing L3");
  check(classify(s,7,true,false)==Reading::On,"any live phase");
  s.phases[0]={0,true,false};
  check(classify(s,7,true,false)==Reading::Unknown,"partial zero not all off");
  s.phases[2]={0,true,false};
  check(classify(s,7,true,false)==Reading::Off,"all three zero");
  s.phases[2]={75,true,false};
  check(classify(s,7,true,false)==Reading::Unknown,"hysteresis band");
  s.phases[2]={220,true,true};
  check(classify(s,7,true,false)==Reading::Unknown,"meter fault not live");
  s=good(0,1); s.auth_required=true;
  check(classify(s,1,true,true)==Reading::Unknown,"auth error");
  s.auth_required=false; s.model_verified=false;
  check(classify(s,1,true,true)==Reading::Unknown,"identity unverified");
  s.reason=Reason::NoResponse;
  check(classify(s,1,true,false)==Reading::Unknown,"ambiguous transport");
  check(classify(s,1,true,true)==Reading::Unreachable,"qualified transport failure");
  check(classify(s,1,false,true)==Reading::Unknown,"LAN failure");
  s=good(0,1); s.enabled=false;
  check(classify(s,1,true,true)==Reading::Unknown,"disabled");
  s.enabled=true; s.configured=false;
  check(classify(s,1,true,true)==Reading::Unknown,"unconfigured");
  s=good(0,1);
  check(classify(s,8,true,false)==Reading::Unknown,"invalid mask");
  Adapter a; a.configure(1,1);
  check(a.feed(s,0,true,false),"initial observation");
  check(a.policy.next(0,true,true,true)==Action::Ping,"on ready");
  s=good(1000,2); s.reason=Reason::NoResponse;
  check(a.feed(s,1000,true,true),"first failed attempt");
  check(!a.feed(s,11000,true,true),"repeated snapshot ignored");
  check(!a.feed(s,61000,true,true),"stale snapshot ignored");
  check(a.policy.next(61000,true,true,true)==Action::None,"one failure not 60s");
  for(unsigned i=0;i<=6;++i){
    s=good(71000+i*10000,3+i); s.reason=Reason::NoResponse;
    if(!a.feed(s,s.completed_ms,true,true)) throw std::runtime_error("feed");
  }
  check(a.policy.next(131000,true,true,true)==Action::PingOff,"continuous failures");
  a.network_lost(132000);
  check(a.policy.next(132000,true,true,true)==Action::None,"network transition");
  a.configure(2,1);
  check(!a.feed(s,132000,true,true),"old epoch ignored");
  s=good(132000,1); s.epoch=2;
  check(a.feed(s,132000,true,false),"new epoch");
  s.sequence=2; s.completed_ms=133000;
  check(!a.feed(s,132000,true,false),"future sample rejected");
  s.completed_ms=132000;
  check(!a.feed(s,132000,true,false),"same timestamp rejected");
  a.configure(2,2);
  check(!a.policy.seen_on,"phase change resets inference");

  Adapter roll;roll.configure(1,1);
  s=good(100,UINT32_MAX);
  check(roll.feed(s,100,true,false),"max sequence accepted");
  s=good(200,1);
  check(roll.feed(s,200,true,false),"rollover accepted");
  s=good(300,UINT32_MAX);
  check(!roll.feed(s,300,true,false),"late pre-rollover ignored");
  s=good(300,0x80000001U);
  check(!roll.feed(s,300,true,false),"ambiguous sequence rejected");
  Adapter skip;skip.configure(1,1);
  s=good(0,1);check(skip.feed(s,0,true,false),"gap fixture on");
  for(unsigned i=0;i<6;++i){
    s=good(1000+i*10000,2+i);s.reason=Reason::NoResponse;
    if(!skip.feed(s,s.completed_ms,true,true)) throw std::runtime_error("gap feed");
  }
  s=good(61000,9);s.reason=Reason::NoResponse;
  check(skip.feed(s,61000,true,true),"missing publication");
  check(skip.policy.next(61000,true,true,true)==Action::None,"missed publication restarts loss window");
  std::cout<<"CHECKS="<<checks<<"\nADAPTER_BYTES="<<sizeof(Adapter)<<'\n';
}
