#include "memory-diagnostic-runtime.h"
#include <cassert>
#include <cstdio>

using namespace usp_memory_window;
using esphome::lvgl::LvglComponent;

int64_t mock_time = 0;
int64_t mock_step = 10;
bool mock_isr = false;
TaskHandle_t mock_task = reinterpret_cast<TaskHandle_t>(1);
unsigned mock_reads = 0;
bool mock_bad_heap = false;
void (*mock_hook)() = nullptr;

int64_t esp_timer_get_time() {
  auto now = mock_time;
  mock_time += mock_step;
  return now;
}

void heap_caps_get_info(multi_heap_info_t *info, uint32_t caps) {
  constexpr uint32_t masks[] = {
    MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT,
    MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA | MALLOC_CAP_8BIT,
    MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT};
  assert(caps == masks[mock_reads++ % 3]);
  info->total_free_bytes = 40000;
  info->largest_free_block = mock_bad_heap ? 40001 : 17000;
  if (mock_hook) mock_hook();
}

void reset() {
  mock_time = 0;
  mock_step = 10;
  mock_isr = false;
  mock_task = reinterpret_cast<TaskHandle_t>(1);
  mock_reads = 0;
  mock_bad_heap = false;
  mock_hook = nullptr;
}

void initialise(DiagnosticRuntime &runtime, LvglComponent &lvgl) {
  reset();
  runtime.bind(&lvgl);
  runtime.page(&lvgl, 0);
}

void finite_samples() {
  DiagnosticRuntime runtime;
  LvglComponent lvgl;
  initialise(runtime, lvgl);
  TaskCapture out;
  assert(!runtime.ready(&lvgl));
  mock_time = 60000000;
  assert(runtime.ready(&lvgl));
  assert(!runtime.ready(&lvgl));
  assert(!runtime.sample(lvgl, true, out));
  assert(mock_reads == 0);
  for (unsigned i = 0; i < 8; ++i) {
    mock_time = 62000000 + 15010000LL * i;
    assert(runtime.ready(&lvgl));
    assert(runtime.sample(lvgl, false, out));
    assert(out.result.status == CombinedStatus::Reviewable);
    assert(out.result.captured);
    assert(!runtime.sample(lvgl, false, out));
  }
  assert(mock_reads == 24);
  mock_time = 200000000;
  assert(!runtime.ready(&lvgl));
  assert(!runtime.sample(lvgl, false, out));
}

void failure_cases() {
  for (unsigned i = 0; i < 7; ++i) {
    DiagnosticRuntime runtime;
    LvglComponent lvgl;
    initialise(runtime, lvgl);
    TaskCapture out;
    mock_time = 60000000;
    if (i == 0) mock_isr = true;
    if (i == 1) mock_task = reinterpret_cast<TaskHandle_t>(2);
    if (i == 2) runtime.bind(&lvgl);
    if (i < 3) {
      assert(!runtime.ready(&lvgl));
      assert(!runtime.sample(lvgl, false, out));
      assert(mock_reads == 0);
    } else {
      if (i == 3) mock_step = 1000;
      if (i == 4) mock_bad_heap = true;
      if (i == 5) mock_hook = [] { mock_task = reinterpret_cast<TaskHandle_t>(2); };
      if (i == 6) mock_time = -1;
      const bool captured = runtime.sample(lvgl, false, out);
      if (i == 6) assert(!captured && mock_reads == 0);
      else {
        assert(captured && mock_reads == 3);
        const auto expected = i == 3 ? CombinedStatus::OverBudget :
            i == 4 ? CombinedStatus::InvalidHeap : CombinedStatus::ContextChanged;
        assert(out.result.status == expected);
      }
    }
    mock_isr = false;
    mock_task = reinterpret_cast<TaskHandle_t>(1);
    mock_time = 120000000;
    assert(!runtime.ready(&lvgl));
    assert(!runtime.sample(lvgl, false, out));
  }
}

void deadline() {
  DiagnosticRuntime runtime;
  LvglComponent lvgl;
  initialise(runtime, lvgl);
  TaskCapture out;
  mock_time = 60000000;
  assert(runtime.ready(&lvgl));
  assert(!runtime.sample(lvgl, true, out));
  mock_time = 240000000;
  assert(!runtime.ready(&lvgl));
  assert(!runtime.sample(lvgl, false, out));
  assert(mock_reads == 0);
}

int main(int argc, char **) {
  finite_samples();
  failure_cases();
  if (argc == 1) deadline();
  std::puts(argc == 1 ? "RUNTIME472=PASS finite busy cadence 7_fail_closed deadline"
                       : "RUNTIME472_BASELINE=PASS deadline_not_exercised");
}
