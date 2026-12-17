#include "usp_svitlo_worker_handoff.h"
#include <array>
#include <atomic>
#include <iostream>
#include <stdexcept>
#include <thread>
using namespace usp_svitlo_handoff;
using usp_svitlo_observation::Reason;
using usp_svitlo_power::Action;
unsigned checks=0;
void ck(bool ok,const char *n){if(!ok)throw std::runtime_error(n);++checks;std::cout<<"PASS "<<n<<'\n';}
Sample sample(uint64_t t,uint32_t seq,float v,uint64_t epoch=1){
  return {epoch,t,seq,Reason::Ready,true,false,true,true,{{{v,true,false},{0,true,false},{0,true,false}}}};
}
int main(){
  Handoff h;
  ck(h.configure(100,1,1,1,true,true),"configure");
  ck(!h.feed(sample(99,1,220),101,true,false),"pre-config sample");
  ck(!h.feed(sample(100,1,220),101,true,false),"same tick boundary");
  ck(h.feed(sample(102,1,220),102,true,false),"new sample");
  ck(h.network_lost(103),"network lost");
  ck(!h.feed(sample(102,2,220),104,true,false),"old sample after network loss");
  ck(!h.dispatch(104,1,true,true).id,"no stale on");
  ck(h.feed(sample(105,2,220),105,true,false),"new observation");
  ck(!h.dispatch(104,1,true,true).id,"clock regression");
  ck(!h.dispatch(105,1,true,false).id,"no lease");
  std::array<Ticket,16> results{};
  std::array<std::thread,16> threads;
  std::atomic<bool> go{false};
  for(unsigned i=0;i<threads.size();++i)
    threads[i]=std::thread([&,i]{while(!go.load(std::memory_order_acquire))std::this_thread::yield();results[i]=h.dispatch(105,1,true,true);});
  go.store(true,std::memory_order_release);
  for(auto &t:threads)t.join();
  unsigned admitted=0;Ticket first;
  for(const auto&t:results)if(t.id){++admitted;first=t;}
  ck(admitted==1,"one of 16 concurrent dispatches");
  ck(first.action==Action::Ping,"admitted on");
  ck(h.configure(106,2,1,2,true,true),"phase reconfigure");
  ck(!h.feed(sample(105,3,220),107,true,false),"same meter old phase sample");
  ck(!h.dispatch(107,2,true,true).id,"active old ticket");
  ck(h.finish(first.id,106,429,true,120000)==Result::Stale,"old 429 with delayed timestamp");
  ck(h.feed(sample(120106,4,220),120106,true,false),"fresh after cooldown wait");
  ck(!h.dispatch(120106,2,true,true).id,"cooldown based on admitted clock");
  auto t=h.dispatch(120107,2,true,true);
  ck(!t.id,"selected zero needs debounce");
  ck(h.configure(120108,3,2,1,true,true),"new meter config");
  ck(!h.feed(sample(120109,5,220,1),120109,true,false),"old meter epoch");
  ck(h.feed(sample(120110,1,220,2),120110,true,false),"new meter observation");
  t=h.dispatch(120110,3,true,true);
  ck(t.id&&t.action==Action::Ping,"current request");
  ck(h.finish(t.id,120111,202,true,0)==Result::Pending,"pending response");
  ck(h.ambiguous_count()==1,"diagnostics locked");
  ck(!h.feed(sample(180110,2,220,2),180110,false,false),"LAN down invalidation");
  ck(!h.dispatch(180110,3,true,true).id,"no send on stale LAN");
  ck(h.feed(sample(180111,3,220,2),180111,true,false),"fresh recovered LAN");
  t=h.dispatch(180111,3,true,true);
  ck(t.id&&t.action==Action::Ping,"recovery heartbeat");
  ck(h.finish(t.id,180112,200,true,0)==Result::Acknowledged,"ack");
  ck(h.ambiguous_count()==1,"old ambiguity retained");
  std::cout<<"CHECKS="<<checks<<"\nHANDOFF_BYTES="<<sizeof(Handoff)<<'\n';
}
