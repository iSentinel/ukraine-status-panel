#include "shelly_3ct63_session_stage.h"

#include <cassert>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <string>

using usp_shelly_stage::ThreeCt63Session;

static const std::string kValid =
    R"({"id":0,"a_voltage":216.7,"a_freq":50.01,"a_errors":[],)"
    R"("b_voltage":221.2,"b_freq":49.99,"b_errors":[],)"
    R"("c_voltage":225.4,"c_freq":50.0,"c_errors":[],"errors":[]})";

static void expect_unavailable(ThreeCt63Session &session,
                               uint32_t time) {
  const auto sample = session.current(time);
  assert(!sample.valid && std::isnan(sample.voltage));
}

static void cannot_start_without_owner_gates() {
  ThreeCt63Session session;
  expect_unavailable(session, 1000);
  for (unsigned missing = 0; missing < 4; ++missing) {
    const bool ip = missing != 0;
    const bool identity = missing != 1;
    const bool hardware = missing != 2;
    const bool enabled = missing != 3;
    session.configure(ip, identity, hardware, enabled, 0);
    assert(!session.enabled());
    assert(!session.observe(200, true, true, 1000, 1000, 15000, kValid));
    expect_unavailable(session, 1000);
  }
  session.configure(true, true, true, true, 3);
  assert(!session.enabled());
  expect_unavailable(session, 1000);
}

static void restore_and_change_phase() {
  ThreeCt63Session session;
  session.configure(true, true, true, true, 1);
  assert(session.observe(200, true, true, 1000, 900, 1000, kValid));
  assert(std::fabs(session.current(1001).voltage - 221.2f) < 0.01f);
  session.configure(true, true, true, true, 2);
  expect_unavailable(session, 1001);
  assert(session.observe(200, true, true, 1002, 1002, 1000, kValid));
  assert(std::fabs(session.current(1002).voltage - 225.4f) < 0.01f);
  session.disconnect();
  expect_unavailable(session, 1002);
  assert(session.enabled());
}

static void stale_data_and_failed_transport() {
  ThreeCt63Session session;
  session.configure(true, true, true, true, 0);
  assert(session.observe(200, true, true, 1000, 1000, 500, kValid));
  expect_unavailable(session, 1501);
  assert(session.observe(200, true, true, 2000, 2000, 500, kValid));
  assert(!session.observe(503, true, true, 2001, 2001, 500, kValid));
  expect_unavailable(session, 2001);
  assert(!session.observe(200, false, true, 2002, 2002, 500, kValid));
  assert(!session.observe(200, true, false, 2002, 2002, 500, kValid));
  assert(!session.observe(200, true, true, 2002, 2002, 0, kValid));
  assert(!session.observe(200, true, true, 2002, 2002, 60001, kValid));
  expect_unavailable(session, 2002);
}

static void one_phase_fault_invalidates_all() {
  ThreeCt63Session session;
  session.configure(true, true, true, true, 0);
  assert(session.observe(200, true, true, 1000, 1000, 1000, kValid));
  const std::string bad = R"({"id":0,"a_voltage":216.7,"a_freq":50.01,)"
      R"("b_voltage":null,"b_freq":49.99,)"
      R"("c_voltage":225.4,"c_freq":50.0,"errors":[]})";
  assert(!session.observe(200, true, true, 1100, 1100, 1000, bad));
  expect_unavailable(session, 1101);
}

static void preserve_voltage_warning() {
  ThreeCt63Session session;
  session.configure(true, true, true, true, 0);
  auto flagged = kValid;
  const std::string marker = "\"a_errors\":[]";
  const auto at = flagged.find(marker);
  assert(at != std::string::npos);
  flagged.replace(at, marker.size(),
                  "\"a_errors\":[],\"a_flags\":[\"undervoltage\"]");
  assert(session.observe(200, true, true, 3000, 3000, 1000, flagged));
  const auto sample = session.current(3000);
  assert(sample.valid && sample.warning && sample.voltage > 0.0f);
  session.disconnect();
  expect_unavailable(session, 3001);
}

static void rollover_and_identity_revocation() {
  ThreeCt63Session session;
  session.configure(true, true, true, true, 0);
  assert(session.observe(200, true, true, 100,
                         UINT32_MAX - 100, 1000, kValid));
  assert(session.current(101).valid);
  expect_unavailable(session, 2000);
  session.configure(false, false, false, true, 0);
  assert(!session.enabled());
  expect_unavailable(session, 100);
}

int main() {
  cannot_start_without_owner_gates();
  restore_and_change_phase();
  stale_data_and_failed_transport();
  one_phase_fault_invalidates_all();
  rollover_and_identity_revocation();
  preserve_voltage_warning();
  std::cout << "SHELLY_3CT63_SESSION_NATIVE=PASS cases=6 "
               "gates_failclosed stale_cleared phase_reset "
               "disconnect_unavailable rollover_valid no_hardware\n";
}
