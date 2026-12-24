#include "memory-schedule-model.h"
#include <cassert>
#include <cstdio>
using usp_memory_window::Schedule;

int main() {
  Schedule s(100, 3);
  assert(!s.admit(0, true));
  assert(s.admit(1, false));
  assert(!s.admit(2, false));
  s.complete(true);
  assert(!s.admit(100, false));
  assert(!s.admit(101, true));
  assert(s.admit(1000, false));  // No backlog or catch-up.
  s.complete(true);
  assert(!s.admit(1001, false));
  assert(s.admit(1100, false));
  s.complete(true);
  assert(!s.enabled() && !s.admit(1200, false));
  Schedule slow(100, 2);
  assert(slow.admit(0, false));
  slow.complete(false);
  assert(!slow.enabled() && !slow.admit(1000, false));
  Schedule reverse(100, 2);
  assert(!reverse.admit(100, true));
  assert(!reverse.admit(99, false) && !reverse.enabled());
  Schedule misuse(100, 1);
  misuse.complete(true);
  assert(!misuse.enabled());
  Schedule zero(0, 2);
  assert(!zero.admit(0, false));
  Schedule no_count(100, 0);
  assert(!no_count.admit(0, false));
  std::puts("MEMORY_SCHEDULE=PASS rate busy in_flight no_catchup limit budget clock misuse");
}
