#include "pro3em_freshness.h"

#include <cassert>
#include <cstdint>
#include <iostream>

using esphome::usp_shelly_pro3em_fresh::sample_is_fresh;

int main() {
  assert(sample_is_fresh(1000, 1000, 20000, true));
  assert(sample_is_fresh(21000, 1000, 20000, true));
  assert(!sample_is_fresh(21001, 1000, 20000, true));
  assert(!sample_is_fresh(1000, 1000, 20000, false));
  assert(!sample_is_fresh(1000, 1000, 0, true));
  assert(sample_is_fresh(50, UINT32_MAX - 100, 151, true));
  assert(!sample_is_fresh(51, UINT32_MAX - 100, 151, true));
  assert(!sample_is_fresh(50, UINT32_MAX - 100, 151, false));
  std::cout << "PRO3EM_FRESHNESS_NATIVE=PASS checks=8 "
               "network_loss=1 wraparound=1 no_device=1\n";
}
