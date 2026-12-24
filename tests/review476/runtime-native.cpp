#include "memory-diagnostic-runtime.h"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace usp_memory_window;
using esphome::lvgl::LvglComponent;

int64_t mock_time = 0, mock_step = 10;
bool mock_isr = false, mock_bad_heap = false;
TaskHandle_t mock_task = reinterpret_cast<TaskHandle_t>(1);
unsigned mock_reads = 0;
int64_t esp_timer_get_time() { auto t = mock_time; mock_time += mock_step; return t; }
void heap_caps_get_info(multi_heap_info_t *info, uint32_t caps) {
  constexpr uint32_t masks[] = {
    MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT,
    MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA | MALLOC_CAP_8BIT};
  assert(mock_reads % 3 < 2);
  assert(caps == masks[mock_reads++ % 3]);
  info->total_free_bytes = 40000;
  info->largest_free_block = mock_bad_heap ? 40001 : 17000;
}
size_t heap_caps_get_free_size(uint32_t caps) {
  assert(caps == (MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  assert(mock_reads++ % 3 == 2);
  return 3900116;
}
void reset() {
  mock_time = 0; mock_step = 10; mock_reads = 0;
  mock_isr = false; mock_bad_heap = false;
  mock_task = reinterpret_cast<TaskHandle_t>(1);
}
void init(DiagnosticRuntime &r, LvglComponent &v) {
  reset();
  r.page(&v, 1);  // Setup precedes owner binding.
  assert(!r.ready(&v, 1));
  assert(std::strcmp(r.report(&v), "PENDING") == 0);
}
void tick(DiagnosticRuntime &r, LvglComponent &v, int64_t t, bool busy) {
  mock_time = t;
  TaskCapture out{};
  if (r.ready(&v, 1)) r.sample(v, busy ? Reason::Paused : Reason::Ready, out);
}
void busy() {
  DiagnosticRuntime r; LvglComponent v;
  init(r,v);
  for (int64_t t=60000000; t<240000000; t+=1000000) tick(r,v,t,true);
  tick(r,v,240000000,true);
  const char *expected="v=4 end=1 polls=180 busy=180 cooldown=0 attempts=0 ok=0 fail=0 reasons=180,0,0,0,0,0,0,0";
  assert(std::strcmp(r.report(&v),expected)==0 && mock_reads==0);
  tick(r,v,300000000,false);
  assert(std::strcmp(r.report(&v),expected)==0 && mock_reads==0);
}
void complete() {
  DiagnosticRuntime r; LvglComponent v;
  init(r,v);
  for (int64_t t=60000000; t<240000000; t+=1000000) tick(r,v,t,false);
  const char *expected="v=4 end=2 polls=106 busy=0 cooldown=98 attempts=8 ok=8 fail=0 reasons=0,0,0,0,0,0,0,0";
  assert(std::strcmp(r.report(&v),expected)==0 && mock_reads==24);
  for (unsigned i=0;i<100;++i) assert(std::strcmp(r.report(&v),expected)==0);
  assert(mock_reads==24);
}
void errors() {
  for(unsigned i=0;i<5;++i) {
    DiagnosticRuntime r; LvglComponent v;
    init(r,v);
    if(i==0) {
      mock_task=reinterpret_cast<TaskHandle_t>(2);
      r.page(&v,2);
      assert(std::strcmp(r.report(&v),"OWNER_UNAVAILABLE")==0);
      mock_task=reinterpret_cast<TaskHandle_t>(1);
      tick(r,v,60000000,false);
      assert(std::strstr(r.report(&v),"end=3") && mock_reads==0);
    } else if(i==1) {
      tick(r,v,60000000,true);
      tick(r,v,59999999,false);
      assert(std::strstr(r.report(&v),"end=4") && mock_reads==0);
    } else if(i==2) {
      mock_bad_heap=true;
      tick(r,v,60000000,false);
      assert(std::strstr(r.report(&v),"end=7") && mock_reads==3);
    } else if(i==3) {
      mock_step=1000;
      tick(r,v,60000000,false);
      assert(std::strstr(r.report(&v),"end=6") && mock_reads==3);
    } else {
      mock_isr=true;
      tick(r,v,60000000,false);
      assert(std::strcmp(r.report(&v),"OWNER_UNAVAILABLE")==0 && mock_reads==0);
      mock_isr=false;
      tick(r,v,60000000,false);
      assert(std::strcmp(r.report(&v),"PENDING")==0 && mock_reads==3);
      continue;
    }
    unsigned before=mock_reads;
    tick(r,v,120000000,false);
    assert(mock_reads==before);
  }
}
void mixed_reasons() {
  DiagnosticRuntime r; LvglComponent v;
  init(r,v);
  for (unsigned n=0;n<8;++n) {
    mock_time=60000000+n*1000000;
    TaskCapture out{};
    assert(r.ready(&v,1));
    assert(!r.sample(v,static_cast<Reason>(n+1),out));
  }
  tick(r,v,240000000,true);
  assert(std::strcmp(r.report(&v),
      "v=4 end=1 polls=8 busy=8 cooldown=0 attempts=0 ok=0 fail=0 reasons=1,1,1,1,1,1,1,1")==0);
  assert(mock_reads==0);
}
void invalid_report() {
  usp_memory_terminal::Report r{};
  r.end=End::Deadline;
  r.polls=1; r.busy=1;
  char buf[usp_memory_terminal::kReportBytes]{};
  assert(!usp_memory_terminal::format_terminal(r,buf,sizeof(buf)));
  r.reasons[0]=1;
  assert(usp_memory_terminal::format_terminal(r,buf,sizeof(buf)));
  assert(!usp_memory_terminal::format_terminal(r,buf,5));
}
void dense_busy() {
  DiagnosticRuntime r; LvglComponent v;
  init(r,v);
  for (int64_t t=60000000; t<240000000; t+=37020) tick(r,v,t,true);
  tick(r,v,240000000,true);
  assert(std::strstr(r.report(&v),"v=4 end=1"));
  assert(mock_reads==0);
}
void dense_ready() {
  DiagnosticRuntime r; LvglComponent v;
  init(r,v);
  for (int64_t t=60000000; t<240000000; t+=37020) tick(r,v,t,false);
  assert(std::strstr(r.report(&v),"v=4 end=2"));
  assert(mock_reads==24);
}
int main() {
  dense_busy(); dense_ready();
  busy(); complete(); errors(); mixed_reasons(); invalid_report();
  std::puts("RUNTIME476_NATIVE=PASS busy_zero complete_8 repeated_read owner clock heap budget ISR mixed_reasons invalid_report");
}
