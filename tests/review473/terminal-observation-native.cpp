#include "terminal-observation.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>
using namespace usp_memory_terminal;

void invariant(Report r) {
  assert(r.polls == r.busy + r.cooldown + r.attempts);
  assert(r.attempts == r.successes + r.failures + unsigned(r.pending));
  assert(r.polls <= 180 && r.attempts <= 8);
}

void busy_deadline() {
  Observation o;
  assert(!o.poll(0, true));
  for (int64_t t = 60000000; t < 240000000; t += 1000000)
    assert(!o.poll(t, true));
  assert(!o.poll(240000000, false));
  auto r = o.report();
  assert(r.end == End::Deadline && r.busy == 180 && r.attempts == 0);
  invariant(r);
  o.latch(End::InvalidOwner);
  assert(o.report().end == End::Deadline);
}

void successful() {
  Observation o;
  for (int64_t t = 60000000; t < 240000000; t += 1000000) {
    if (o.poll(t, false)) o.complete(End::Running);
    if (o.report().end != End::Running) break;
  }
  auto r = o.report();
  assert(r.end == End::Complete && r.attempts == 8 && r.successes == 8);
  invariant(r);
  assert(!o.poll(200000000, false));
}

void faults() {
  for (End why : {End::InvalidOwner, End::InvalidClock, End::InvalidContext,
                  End::OverBudget, End::InvalidHeap, End::Protocol}) {
    Observation o;
    assert(o.poll(60000000, false));
    o.complete(why);
    auto r = o.report();
    assert(r.end == why && r.failures == 1 && r.successes == 0);
    invariant(r);
    assert(!o.poll(80000000, false));
  }
  Observation pre;
  pre.latch(End::InvalidOwner);
  pre.latch(End::OverBudget);
  assert(!pre.poll(60000000, false));
  assert(pre.report().end == End::InvalidOwner && pre.report().attempts == 0);
  Observation concurrent;
  assert(concurrent.poll(60000000, false));
  concurrent.latch(End::InvalidOwner);
  concurrent.complete(End::Running);
  assert(concurrent.report().end == End::InvalidOwner && concurrent.report().failures == 1);
  invariant(concurrent.report());
  Observation reverse;
  assert(!reverse.poll(60000000, true));
  assert(!reverse.poll(59999999, false));
  assert(reverse.report().end == End::InvalidClock);
  Observation misuse;
  misuse.complete(End::Running);
  assert(misuse.report().end == End::Protocol);
  Observation pending;
  assert(pending.poll(60000000, false));
  assert(!pending.poll(61000000, false));
  assert(pending.report().end == End::Protocol);
  invariant(pending.report());
}

int main() {
  busy_deadline();
  successful();
  faults();
  std::puts("TERMINAL473_NATIVE=PASS full_busy_deadline complete_8 fault_outcomes first_reason pending reverse_clock");
}
