#include "usp_svitlo_delivery_gate.h"
#include <iostream>
#include <stdexcept>
using namespace usp_svitlo_delivery;
unsigned checks=0;
void check(bool ok,const char *name) {
  if(!ok) throw std::runtime_error(name);
  ++checks;std::cout<<"PASS "<<name<<'\n';
}
int main() {
  Gate g;
  check(!g.begin(0,1,Action::Ping).id,"not configured");
  g.configure(1);
  check(!g.begin(0,1,Action::None).id,"no action");
  auto t=g.begin(0,1,Action::Ping);
  check(t.id && t.epoch==1 && t.action==Action::Ping,"initial ticket");
  check(!g.begin(60000,1,Action::PingOff).id,"single in flight");
  g.configure(2);
  check(!g.begin(60000,2,Action::PingOff).id,"configuration retains inflight");
  check(g.finish(t.id,1000,200,true,0)==Result::Stale,"stale acknowledgement");
  check(!g.begin(59999,2,Action::Ping).id,"spacing survives change");
  check(!g.begin(60000,1,Action::Ping).id,"old epoch denied");
  t=g.begin(60000,2,Action::PingOff);
  check(t.id && t.epoch==2,"current epoch admitted");
  check(g.finish(t.id+1,61000,200,true,0)==Result::Ignored,"wrong ticket");
  check(g.finish(t.id,59999,200,true,0)==Result::Ignored,"clock regression");
  check(g.finish(t.id,61000,429,true,120000)==Result::Failed,"rate limited");
  check(g.not_before==181000,"server cooldown");
  g.configure(3);
  check(!g.begin(180999,3,Action::Ping).id,"cooldown survives change");
  t=g.begin(181000,3,Action::Ping);
  check(t.id!=0,"cooldown expired");
  check(g.finish(t.id,182000,202,true,0)==Result::Pending,"202 not acknowledged");
  check(g.finish(t.id,182000,200,true,0)==Result::Ignored,"duplicate completion");
  t=g.begin(241000,3,Action::Ping);
  check(g.finish(t.id,242000,200,false,0)==Result::Failed,"transport failure not ack");
  t=g.begin(301000,3,Action::Ping);
  check(g.finish(t.id,302000,200,true,0)==Result::Acknowledged,"200 acknowledged");
  g.configure(2);
  check(!g.begin(361000,2,Action::Ping).id,"epoch regression ignored");
  t=g.begin(361000,3,Action::PingOff);
  g.configure(4);
  check(g.finish(t.id,362000,429,true,0)==Result::Stale,"old 429 still cooldown");
  check(g.not_before==422000,"minimum 429 cooldown");
  check(!g.begin(421999,4,Action::Ping).id,"old cooldown enforced");
  t=g.begin(422000,4,Action::Ping);
  check(g.finish(t.id,423000,200,true,UINT64_MAX)==Result::Acknowledged,"saturating cooldown");
  check(g.not_before==UINT64_MAX,"no wraparound");
  check(!g.begin(500000,4,Action::Ping).id,"overflow fails closed");
  Gate ids;ids.configure(1);ids.next_id=UINT64_MAX;
  t=ids.begin(0,1,Action::Ping);
  check(t.id==UINT64_MAX,"last ticket");
  check(ids.finish(t.id,1,200,true,0)==Result::Acknowledged,"last ack");
  check(!ids.begin(60000,1,Action::Ping).id,"ticket rollover fails closed");
  std::cout<<"CHECKS="<<checks<<"\nGATE_BYTES="<<sizeof(Gate)<<'\n';
}
