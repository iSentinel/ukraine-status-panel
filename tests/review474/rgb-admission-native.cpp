#include "rgb-admission.h"
#include <cassert>
#include <cstdio>

using namespace usp_memory_admission;
int main() {
  unsigned tested = 0, ready = 0;
  // Exhaust all 256 combinations of the eight explicit predicates.
  for (unsigned mask = 0; mask < 256; ++mask) {
    const Snapshot s{bool(mask & 1), bool(mask & 2), bool(mask & 4),
                     bool(mask & 8), bool(mask & 16), bool(mask & 32),
                     bool(mask & 64), bool(mask & 128)};
    const bool expected = s.owner && !s.paused &&
        s.exact_native_single_display && !s.failed_display &&
        s.handler_returned && s.frame_presented && s.frame_complete && s.submit_ok;
    const auto result = evaluate(s);
    assert((result == Reason::Ready) == expected);
    if (result == Reason::Ready) ++ready;
    ++tested;
  }
  assert(ready == 1);
  Snapshot s{true, false, true, false, true, true, true, true};
  // Scheduler LOOP_DONE is deliberately not an admission input.
  assert(evaluate(s) == Reason::Ready);
  s.submit_ok = false;
  assert(evaluate(s) == Reason::SubmitFailed);
  s.submit_ok = true;
  s.frame_complete = false;
  assert(evaluate(s) == Reason::IncompleteFrame);
  s.frame_presented = false;
  assert(evaluate(s) == Reason::MissingFrame);
  s.failed_display = true;
  assert(evaluate(s) == Reason::FailedDisplay);
  s.exact_native_single_display = false;
  assert(evaluate(s) == Reason::Unsupported);
  s.paused = true;
  assert(evaluate(s) == Reason::Paused);
  s.owner = false;
  assert(evaluate(s) == Reason::InvalidOwner);
  std::printf("RGB_ADMISSION_MODEL_PASS exhaustive=%u ready=%u\n", tested, ready);
}
