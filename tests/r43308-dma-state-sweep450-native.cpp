#include "usp_dma_transfer_guard.h"

#include <cassert>
#include <cstdint>
#include <iostream>

using usp_dma_guard::TransferGuard;

struct Statistics {
  uint64_t states{0};
  uint64_t leaves{0};
  uint64_t quarantined{0};
  uint64_t faulted{0};
  uint64_t completions{0};
};

void assert_ownership(const TransferGuard &guard, Statistics &stats) {
  ++stats.states;
  const bool idle = guard.phase() == TransferGuard::Phase::IDLE;
  assert(guard.can_reuse() == idle);
  assert(guard.request_reset() == idle);
  if (!idle) assert(guard.active_id() != 0);
  if (guard.phase() == TransferGuard::Phase::QUARANTINED)
    ++stats.quarantined;
  if (guard.phase() == TransferGuard::Phase::FAULTED)
    ++stats.faulted;
  stats.completions += guard.completions() != 0;
}

void apply(TransferGuard &guard, unsigned operation) {
  const auto old = guard.phase();
  const auto id = guard.active_id();
  const auto completions = guard.completions();
  const auto timeouts = guard.timeouts();
  const auto faults = guard.faults();
  switch (operation) {
    case 0: {
      const auto started = guard.begin();
      assert((started != 0) == (old == TransferGuard::Phase::IDLE));
      break;
    }
    case 1: guard.submission_result(id, true); break;
    case 2: guard.submission_result(id, false); break;
    case 3: guard.complete(id); break;
    case 4: guard.wait_timeout(id); break;
    case 5: assert(!guard.complete(id + 1U)); break;
    case 6: assert(!guard.complete(0)); break;
    case 7: {
      const bool idle = old == TransferGuard::Phase::IDLE;
      assert(guard.request_reset() == idle);
      break;
    }
    default: assert(false);
  }
  assert(guard.completions() >= completions);
  assert(guard.timeouts() >= timeouts);
  assert(guard.faults() >= faults);
  if (old == TransferGuard::Phase::FAULTED) {
    assert(guard.phase() == TransferGuard::Phase::FAULTED);
    assert(!guard.can_reuse());
  }
  if (old == TransferGuard::Phase::QUARANTINED && operation != 3) {
    assert(guard.phase() == TransferGuard::Phase::QUARANTINED);
    assert(!guard.can_reuse());
  }
}

void enumerate(TransferGuard guard, unsigned depth, Statistics &stats) {
  assert_ownership(guard, stats);
  if (depth == 0) {
    ++stats.leaves;
    return;
  }
  for (unsigned operation = 0; operation < 8; ++operation) {
    TransferGuard next = guard;
    apply(next, operation);
    enumerate(next, depth - 1, stats);
  }
}

int main() {
  Statistics stats;
  enumerate(TransferGuard{}, 6, stats);
  assert(stats.leaves == 262144);
  assert(stats.quarantined > 0);
  assert(stats.faulted > 0);
  std::cout << "R43308_DMA_SWEEP450=PASS leaves=" << stats.leaves
            << " states=" << stats.states
            << " quarantined=" << stats.quarantined
            << " faulted=" << stats.faulted
            << " serialized_callbacks=1 physical_dma=0\n";
}
