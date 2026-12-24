#include "shelly_recovery_stage.h"

#include <cassert>
#include <cmath>
#include <iostream>

using namespace usp_shelly_stage;

Identity three_identity() {
  return parse_identity(
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"triphase"})");
}

Settings three_settings(int phase) {
  return {Model::PRO_3EM, Mode::TRIPHASE, "shelly.lan",
          true, true, -1, phase};
}

void verify_outage_recovery() {
  VoltageState state;
  state.configure(three_identity(), three_settings(1));
  assert(state.request().valid);
  assert(state.observe(200, true, true, 1000, 1000, 10000,
      R"({"id":0,"b_voltage":213.1,"b_errors":[]})"));
  assert(std::fabs(state.current(1001).voltage - 213.1f) < 0.01f);
  state.disconnect();
  assert(!state.current(1002).valid);
  assert(!state.observe(503, false, false, 2000, 2000, 10000,
      R"({"id":0,"b_voltage":213.1})"));
  assert(!state.current(2001).valid);
  assert(state.observe(200, true, true, 3000, 3000, 10000,
      R"({"id":0,"b_voltage":216.8,"b_errors":[]})"));
  assert(std::fabs(state.current(3001).voltage - 216.8f) < 0.01f);
}

void verify_phase_switch_and_stale() {
  VoltageState state;
  state.configure(three_identity(), three_settings(0));
  assert(state.observe(200, true, true, 0, 0, 5000,
      R"({"id":0,"a_voltage":212.2,"a_errors":[]})"));
  assert(!state.current(5001).valid);
  state.configure(three_identity(), three_settings(2));
  assert(!state.current(5002).valid);
  assert(!state.observe(200, true, true, 6000, 6000, 5000,
      R"({"id":0,"a_voltage":212.2})"));
  assert(!state.current(6001).valid);
  assert(state.observe(200, true, true, 7000, 7000, 5000,
      R"({"id":0,"c_voltage":211.5,"c_errors":[]})"));
  assert(state.current(8000).valid);
}

void verify_invalid_identity_and_errors() {
  VoltageState state;
  const auto bad = parse_identity(
      R"({"gen":2,"model":"unsupported","profile":"triphase"})");
  state.configure(bad, three_settings(1));
  assert(!state.request().valid);
  assert(!state.observe(200, true, true, 100, 100, 10000,
      R"({"id":0,"b_voltage":210.1})"));
  state.configure(three_identity(), three_settings(1));
  assert(!state.observe(200, true, true, 200, 200, 10000,
      R"({"id":0,"b_voltage":210.1,"b_errors":["meter"]})"));
  assert(!state.current(201).valid);
}

void verify_wraparound() {
  VoltageState state;
  const auto em50 = parse_identity(
      R"({"gen":2,"model":"SPEM-002CEBEU50"})");
  state.configure(em50, Settings{Model::PRO_EM50, Mode::EM1,
      "192.0.2.178", true, true, 0, -1});
  assert(state.observe(200, true, true, 20, UINT32_MAX - 50, 1000,
      R"({"id":0,"voltage":220.5})"));
  assert(state.current(21).valid);
  assert(!state.current(2000).valid);
}

int main() {
  verify_outage_recovery();
  verify_phase_switch_and_stale();
  verify_invalid_identity_and_errors();
  verify_wraparound();
  std::cout << "SHELLY_RECOVERY_STAGE=PASS disconnect recover change stale\n";
}
