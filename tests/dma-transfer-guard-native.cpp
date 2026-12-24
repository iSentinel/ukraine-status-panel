#include "usp_dma_transfer_guard.h"

#include <cassert>
#include <cstdio>

using usp_dma_guard::TransferGuard;

static void early_callback() {
  TransferGuard guard;
  const auto id = guard.begin();
  assert(id && guard.complete(id));
  assert(guard.early_completion_pending() && !guard.can_reuse());
  assert(!guard.request_reset() && guard.begin() == 0);
  assert(!guard.complete(id));  // Duplicate cannot release the buffer.
  assert(guard.submission_result(id, true));
  assert(guard.can_reuse() && guard.completions() == 1);
  assert(!guard.complete(id));
}

static void contradictory_driver() {
  TransferGuard guard;
  const auto id = guard.begin();
  assert(guard.complete(id));
  assert(!guard.submission_result(id, false));
  assert(guard.phase() == TransferGuard::Phase::FAULTED);
  assert(guard.faults() == 1 && !guard.can_reuse());
  assert(!guard.request_reset() && guard.begin() == 0);
  assert(!guard.complete(id));
}

static void stale_callback() {
  TransferGuard guard;
  const auto old = guard.begin();
  assert(guard.submission_result(old, false));
  const auto fresh = guard.begin();
  assert(old != fresh);
  assert(!guard.complete(old));
  assert(!guard.early_completion_pending());
  assert(guard.complete(fresh));
  assert(guard.submission_result(fresh, true));
  assert(guard.can_reuse());
}

static void timeout_callback() {
  TransferGuard guard;
  const auto id = guard.begin();
  assert(guard.submission_result(id, true));
  assert(guard.wait_timeout(id));
  assert(!guard.can_reuse());
  assert(!guard.complete(id + 1));
  assert(guard.complete(id));
  assert(guard.can_reuse() && guard.timeouts() == 1);
}



static void ordered_burst() {
  TransferGuard guard;
  for (unsigned iteration = 0; iteration != 5000; ++iteration) {
    const auto id = guard.begin();
    assert(id != 0);
    switch (iteration % 4) {
      case 0:
        assert(guard.submission_result(id, false)); break;
      case 1:
        assert(guard.complete(id));
        assert(guard.submission_result(id, true)); break;
      case 2:
        assert(guard.submission_result(id, true));
        assert(guard.complete(id)); break;
      default:
        assert(guard.submission_result(id, true));
        assert(guard.wait_timeout(id));
        assert(guard.complete(id)); break;
    }
    assert(guard.can_reuse() && guard.request_reset());
    assert(!guard.complete(id));
  }
  assert(guard.completions() == 3750);
  assert(guard.timeouts() == 1250);
}

int main() {
  ordered_burst();
  early_callback();
  contradictory_driver();
  stale_callback();
  timeout_callback();
  TransferGuard guard;
  assert(guard.can_reuse());
  assert(!guard.complete(1));
  assert(!guard.wait_timeout(0));

  auto id = guard.begin();
  assert(id != 0 && !guard.can_reuse());
  assert(!guard.request_reset());
  assert(!guard.complete(id + 1));
  assert(!guard.submission_result(id + 1, true));
  assert(guard.submission_result(id, false));
  assert(guard.can_reuse() && guard.request_reset());

  const auto accepted = guard.begin();
  assert(accepted != 0 && accepted != id);
  assert(guard.submission_result(accepted, true));
  assert(!guard.can_reuse() && guard.begin() == 0);
  assert(guard.wait_timeout(accepted));
  assert(guard.phase() == TransferGuard::Phase::QUARANTINED);
  assert(!guard.request_reset() && !guard.can_reuse());
  assert(!guard.wait_timeout(accepted));
  assert(!guard.complete(id));
  assert(!guard.complete(accepted + 1));
  assert(!guard.can_reuse());
  assert(guard.complete(accepted));
  assert(guard.can_reuse() && guard.timeouts() == 1);
  assert(guard.completions() == 1);
  assert(!guard.complete(accepted));

  const auto later = guard.begin();
  assert(later > accepted);
  assert(guard.submission_result(later, true));
  assert(guard.complete(later));
  assert(guard.can_reuse() && guard.completions() == 2);
  std::puts("R43308_DMA_OWNERSHIP_NATIVE=PASS "
            "reject_safe accepted_hold timeout_quarantine "
            "stale_callback_denied completion_release reset_requires_idle");
}
