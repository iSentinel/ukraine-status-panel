#include "memory-task-gate.h"
#include <cassert>
#include <cstdio>
using namespace usp_memory_window;

struct Task {
  bool isr{}, owner{true};
  unsigned owner_reads{};
  bool in_isr() { return isr; }
  bool is_owner() { ++owner_reads; return owner; }
};

struct Source {
  unsigned reads{}, heaps{}, pages{};
  uint64_t now{};
  uint64_t clock_us() { return ++now; }
  Context context() { ++reads; return {1, 0, 0}; }
  Heap heap(Capability) { ++heaps; return {100, 50}; }
  PageGate operator()() { ++pages; return {true, 1}; }
};

int main() {
  Task task;
  Source source;
  auto good = capture_on_owner(task, source, source, 100);
  assert(good.admission == TaskAdmission::Admitted);
  assert(good.result.status == CombinedStatus::Reviewable);
  assert(source.heaps == 3);
  source = {}; task = {true, true, 0};
  auto denied = capture_on_owner(task, source, source, 100);
  assert(denied.admission == TaskAdmission::Denied);
  assert(!denied.result.captured && task.owner_reads == 0);
  assert(source.heaps == 0 && source.pages == 0 && source.reads == 0);
  task = {false, false, 0};
  denied = capture_on_owner(task, source, source, 100);
  assert(denied.admission == TaskAdmission::Denied);
  assert(source.heaps == 0 && source.pages == 0 && source.reads == 0);
  std::puts("MEMORY_TASK_GATE=PASS positive=1 negative=2");
}
