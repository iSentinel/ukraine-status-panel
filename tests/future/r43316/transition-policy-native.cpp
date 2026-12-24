#include "usp_transition_policy.h"

#include <cassert>
#include <cstdio>

using namespace usp_transition_policy;

int main() {
  const auto initial = defaults();
  assert(initial.preference == Preference::NONE);
  assert(initial.reduced_motion);
  assert(!choose(initial, {}).animate);

  unsigned scenarios = 0;
  for (unsigned mask = 0; mask != 32; ++mask) {
    for (unsigned budget = 0; budget <= 200; ++budget) {
      Evidence evidence{};
      evidence.dma_flicker_accepted = (mask & 1) != 0;
      evidence.physical_visual_accepted = (mask & 2) != 0;
      evidence.map_cache_preserved = (mask & 4) != 0;
      evidence.artwork_cache_preserved = (mask & 8) != 0;
      evidence.touch_latency_accepted = (mask & 16) != 0;
      evidence.measured_budget_ms = budget;
      auto decision = choose({Preference::SHORT, false}, evidence);
      assert(decision.animate == (mask == 31 && budget > 0));
      assert(decision.duration_ms == (decision.animate
             ? (budget < 160 ? budget : 160) : 0));
      assert(!choose({Preference::NONE, false}, evidence).animate);
      assert(!choose({Preference::SHORT, true}, evidence).animate);
      ++scenarios;
    }
  }
  std::printf("R43316_TRANSITION_POLICY_NATIVE=PASS "
              "scenarios=%u fail_closed=1 max_ms=160\n", scenarios);
}
