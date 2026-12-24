#include "terminal-report.h"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace usp_memory_terminal;

int main() {
  Observation o;
  for (int64_t t = 60000000; t < 240000000; t += 1000000)
    assert(!o.poll(t, true));
  assert(!o.poll(240000000, false));
  const auto r = o.report();
  char text[kReportBytes];
  assert(format_terminal(r, text, sizeof(text)));
  assert(std::strcmp(text, "v=1 end=1 polls=180 busy=180 cooldown=0 attempts=0 ok=0 fail=0") == 0);
  char again[kReportBytes];
  assert(format_terminal(o.report(), again, sizeof(again)));
  assert(std::strcmp(text, again) == 0);
  Report good{End::Complete, 120, 7, 105, 8, 8, 0, false};
  assert(format_terminal(good, text, sizeof(text)));
  Report failed{End::OverBudget, 1, 0, 0, 1, 0, 1, false};
  assert(format_terminal(failed, text, sizeof(text)));
  Report denied{End::InvalidOwner, 0, 0, 0, 0, 0, 0, false};
  assert(format_terminal(denied, text, sizeof(text)));
  Report bad = good;
  bad.end = End::Running;
  assert(!format_terminal(bad, text, sizeof(text)) && text[0] == '\0');
  bad = good; bad.pending = true;
  assert(!format_terminal(bad, text, sizeof(text)));
  bad = good; bad.busy = 181;
  assert(!format_terminal(bad, text, sizeof(text)));
  bad = good; bad.attempts = 7;
  assert(!format_terminal(bad, text, sizeof(text)));
  bad = good; bad.end = End::Deadline;
  assert(!format_terminal(bad, text, sizeof(text)));
  bad = good; bad.end = static_cast<End>(99);
  assert(!format_terminal(bad, text, sizeof(text)));
  bad = good; bad.successes = 7; bad.failures = 1;
  assert(!format_terminal(bad, text, sizeof(text)));
  char tiny[5];
  assert(!format_terminal(good, tiny, sizeof(tiny)) && tiny[0] == '\0');
  assert(!format_terminal(good, nullptr, 128));
  assert(!format_terminal(good, text, 0));
  std::puts("TERMINAL473_REPORT=PASS stable_deadline complete failed denied 10_negatives");
}
