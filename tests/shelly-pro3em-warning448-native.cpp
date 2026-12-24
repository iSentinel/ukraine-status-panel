#include "usp_pro3em_health_448.h"

#include <cassert>
#include <cstdint>
#include <iostream>
#include <string>

using usp_pro3em_health_448::Status;
using usp_pro3em_health_448::phase_names;
using usp_pro3em_health_448::web_status;

Status healthy() {
  Status state{};
  state.enabled = true;
  state.configured = true;
  state.sequence = 12;
  state.reachable = true;
  state.complete = true;
  return state;
}

int main() {
  auto status = healthy();
  assert(web_status(status) == "CONNECTED");
  for (uint8_t mask = 1; mask < 8; ++mask) {
    status.warning_mask = mask;
    const auto expected = "PHASE WARNING " + phase_names(mask);
    assert(web_status(status) == expected);
    assert(expected.find("CONNECTED") == std::string::npos);
  }
  status.warning_mask = 0x04;
  assert(web_status(status) == "PHASE WARNING L3");
  status.meter_error_mask = 0x02;
  assert(web_status(status) == "METER ERROR L2");
  status = healthy();
  status.auth_required = true;
  assert(web_status(status) == "AUTH REQUIRED");
  status.auth_required = false;
  status.reachable = false;
  assert(web_status(status) == "OFFLINE");
  status.reachable = true;
  status.complete = false;
  assert(web_status(status) == "PARTIAL / ERROR");
  status = healthy();
  status.enabled = false;
  assert(web_status(status) == "DISABLED");
  status.enabled = true;
  status.configured = false;
  assert(web_status(status) == "NOT CONFIGURED");
  status.configured = true;
  status.sequence = 0;
  assert(web_status(status) == "WAITING");
  status = healthy();
  status.warning_mask = 0x08;
  assert(web_status(status) == "PARTIAL / ERROR");
  std::cout << "PRO3EM_448_WARNING_NATIVE=PASS all_7_warning_masks "
               "l3_present=1 errors_priority=1 failure_states=1\n";
}
