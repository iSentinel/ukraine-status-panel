#include "usp_dma_transfer_guard.h"

#include <cassert>
#include <cstdint>
#include <cstdio>

using usp_dma_guard::TransferGuard;

static void never_completed_request() {
  TransferGuard guard;
  const uint32_t id = guard.begin();
  assert(id != 0);
  assert(guard.submission_result(id, true));
  assert(guard.wait_timeout(id));
  for (unsigned attempt = 0; attempt < 10000; ++attempt) {
    assert(guard.phase() == TransferGuard::Phase::QUARANTINED);
    assert(!guard.can_reuse());
    assert(!guard.request_reset());
    assert(guard.begin() == 0);
    assert(!guard.wait_timeout(id));
    assert(!guard.complete(id + 1));
  }
  assert(guard.timeouts() == 1);
  assert(guard.completions() == 0);
}

static void late_completion_releases_ownership() {
  TransferGuard guard;
  const uint32_t id = guard.begin();
  assert(guard.submission_result(id, true));
  assert(guard.wait_timeout(id));
  assert(!guard.can_reuse() && !guard.request_reset());
  assert(!guard.complete(id + 1));
  assert(guard.complete(id));
  assert(guard.can_reuse() && guard.request_reset());
  assert(guard.completions() == 1);
  assert(!guard.complete(id));
}

static void stale_completion_must_not_unblock() {
  TransferGuard guard;
  const auto old_id = guard.begin();
  assert(guard.submission_result(old_id, false));
  const auto current = guard.begin();
  assert(current != old_id);
  assert(guard.submission_result(current, true));
  assert(!guard.complete(old_id));
  assert(guard.wait_timeout(current));
  assert(!guard.can_reuse());
  assert(guard.complete(current));
  assert(guard.can_reuse());
}

static void contradictory_early_completion_is_fault() {
  TransferGuard guard;
  const auto id = guard.begin();
  assert(guard.complete(id));
  assert(!guard.submission_result(id, false));
  assert(guard.phase() == TransferGuard::Phase::FAULTED);
  assert(!guard.can_reuse() && !guard.request_reset());
}

int main() {
  never_completed_request();
  late_completion_releases_ownership();
  stale_completion_must_not_unblock();
  contradictory_early_completion_is_fault();
  std::puts("R43308_DMA_NO_CALLBACK_NATIVE=PASS "
            "cases=4 quarantine_attempts=10000 no_buffer_reuse=1");
}
