#include "usp_svitlo_coordinator.h"
#include <iostream>
#include <stdexcept>
using namespace usp_svitlo_coordinator;
using usp_svitlo_observation::Reason;
unsigned checks=0;
void ck(bool ok,const char*n){if(!ok)throw std::runtime_error(n);++checks;std::cout<<"PASS "<<n<<'\n';}
Sample sample(uint64_t t,uint32_t seq,float v,uint64_t epoch=1){
  return {epoch,t,seq,Reason::Ready,true,false,true,true,{{{v,true,false},{0,true,false},{0,true,false}}}};
}
void feed(Coordinator&c,uint64_t t,uint32_t seq,float v,uint64_t e=1){
  if(!c.feed(sample(t,seq,v,e),t,true,false))throw std::runtime_error("feed");
}
int main(){
  Coordinator c;
  ck(c.configure(1,1,1,true,true),"configure");
  feed(c,0,1,220);
  ck(!c.dispatch(0,1,true,false).id,"busy lease no request");
  auto t=c.dispatch(0,1,true,true);
  ck(t.id&&t.action==Action::Ping,"initial heartbeat");
  ck(c.finish(t.id,1,200,true,0)==Result::Acknowledged,"initial ack");
  for(unsigned i=0;i<=6;++i)feed(c,1000+i*10000,2+i,0);
  ck(c.desired(61000,true)==Action::PingOff,"off qualified");
  t=c.dispatch(61000,1,true,true);
  ck(t.id&&t.action==Action::PingOff,"off dispatched");
  const auto off=t;
  ck(c.finish(t.id,61001,202,true,0)==Result::Pending,"queued off");
  ck(c.uncertain.id==off.id&&c.ambiguous_count==1,"ambiguity retained");
  ck(!c.observation.policy.off_acked,"no false ack");
  for(unsigned i=0;i<=6;++i)feed(c,62000+i*10000,9+i,0);
  ck(!c.dispatch(122000,1,true,true).id,"no duplicate off");
  feed(c,123000,16,220);
  ck(c.desired(123000,true)==Action::Ping,"recovery not blocked");
  ck(!c.dispatch(123000,1,true,false).id,"still requires lease");
  t=c.dispatch(123000,1,true,true);
  ck(t.id&&t.action==Action::Ping,"recovery heartbeat");
  ck(c.finish(t.id,123001,200,true,0)==Result::Acknowledged,"recovery ack");
  ck(c.uncertain.id==off.id&&c.ambiguous_count==1,"on ack not old finality");
  ck(!c.reconcile(off.id,1,false,true),"status not finality");
  for(unsigned i=0;i<=6;++i)feed(c,124000+i*10000,17+i,0);
  ck(!c.dispatch(184000,1,true,true).id,"new outage suppressed while ambiguous");
  ck(c.reconcile(off.id,1,true,true),"single verified final result");
  ck(!c.observation.policy.off_acked,"old result not latest delivery");
  t=c.dispatch(184000,1,true,true);
  ck(t.id&&t.action==Action::PingOff,"new off after terminal resolution");
  ck(c.finish(t.id,184001,409,true,0)==Result::Failed,"409 conflict");
  ck(c.ambiguous_count==1&&!c.blocked,"409 ambiguous not auth");
  feed(c,245000,24,220);
  t=c.dispatch(245000,1,true,true);
  ck(t.id&&t.action==Action::Ping,"on after conflict");
  ck(c.finish(t.id,245001,0,false,0)==Result::Failed,"lost reply");
  ck(c.ambiguous_count==2,"multiple ambiguity retained");
  ck(!c.reconcile(c.uncertain.id,1,true,true),"one proof cannot clear multiple");
  ck(c.configure(2,2,1,true,true),"new config");
  ck(c.ambiguous_count==2,"config preserves ambiguity");
  feed(c,305000,1,220,2);
  t=c.dispatch(305000,2,true,true);
  ck(t.id&&t.action==Action::Ping,"new config heartbeat");
  ck(c.configure(3,3,1,true,true),"change during recovery");
  ck(c.finish(t.id,305001,429,true,120000)==Result::Stale,"old 429");
  ck(c.ambiguous_count==2&&c.gate.not_before==425001,"old cooldown and ambiguity retained");
  feed(c,425000,1,220,3);
  ck(!c.dispatch(425000,3,true,true).id,"cooldown");
  t=c.dispatch(425001,3,true,true);
  ck(t.id!=0,"cooldown expiry");
  ck(c.finish(t.id,425002,403,true,0)==Result::Failed&&c.blocked,"auth blocks recovery");
  feed(c,485001,2,220,3);
  ck(!c.dispatch(485001,3,true,true).id,"auth not retried");
  ck(c.configure(4,4,1,true,true),"config reset auth block");
  feed(c,485002,1,220,4);
  ck(!c.dispatch(485002,4,false,true).id,"LAN down");
  c.network_lost(485003);
  ck(!c.dispatch(485003,4,true,true).id,"unknown after network loss");
  feed(c,485004,2,220,4);
  ck(!c.dispatch(501000,4,true,true).id,"stale on never sent");
  feed(c,502000,3,220,4);
  t=c.dispatch(502000,4,true,true);
  ck(t.id&&t.action==Action::Ping,"fresh on only");
  ck(c.finish(t.id,502001,200,true,0)==Result::Acknowledged,"on ack");
  ck(c.ambiguous_count==2,"multiple ambiguity not silently cleared");
  std::cout<<"CHECKS="<<checks<<"\nCOORDINATOR_BYTES="<<sizeof(Coordinator)<<'\n';
}
