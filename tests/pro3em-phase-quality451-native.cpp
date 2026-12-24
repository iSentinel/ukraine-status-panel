#include "usp_pro3em_phase_quality_451.h"
#include "usp_pro3em_health_448.h"

#include <cassert>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <string>

using usp_pro3em_phase_quality_451::marker;
using usp_pro3em_phase_quality_451::needs_attention;
using usp_pro3em_phase_quality_451::outside_normal_voltage;
using usp_pro3em_health_448::Status;
using usp_pro3em_health_448::web_status;

void power_restored_low_phase() {
  const float l1 = 212.9F, l2 = 213.3F, l3 = 202.7F;
  assert(!outside_normal_voltage(true, l1));
  assert(!outside_normal_voltage(true, l2));
  assert(outside_normal_voltage(true, l3));
  assert(std::string(marker(true, false, false, l1)).empty());
  assert(std::string(marker(true, false, false, l2)).empty());
  assert(std::string(marker(true, false, false, l3)) == "!");
  Status state{true, true, false, true, true, 1, 0, 0};
  assert(web_status(state) == "CONNECTED");
  state.warning_mask |= static_cast<uint8_t>(
      outside_normal_voltage(true, l3) ? 0x04U : 0);
  assert(web_status(state) == "PHASE WARNING L3");
}

void boundaries_and_unavailable() {
  assert(outside_normal_voltage(true, 207.0F));
  assert(!outside_normal_voltage(true, 207.01F));
  assert(!outside_normal_voltage(true, 252.99F));
  assert(outside_normal_voltage(true, 253.0F));
  assert(outside_normal_voltage(true, 190.0F));
  assert(outside_normal_voltage(true, 255.0F));
  assert(!outside_normal_voltage(false, 200.0F));
  assert(!outside_normal_voltage(true, NAN));
  assert(std::string(marker(false, false, false, 0.0F)) == "?");
  assert(std::string(marker(true, false, false, NAN)) == "?");
  assert(std::string(marker(true, false, true, 220.0F)) == "!");
  assert(std::string(marker(true, true, false, 220.0F)) == "!");
  assert(!needs_attention(true, false, false, 220.0F));
}

int main() {
  power_restored_low_phase();
  boundaries_and_unavailable();
  std::cout << "PRO3EM_PHASE_QUALITY451_NATIVE=PASS "
               "l3_low_202_7_marked=1 web_warning_l3=1 "
               "unknown_not_zero=1 thresholds=6\n";
}
