#include "shelly_3ct63_phase_frame_stage.h"

#include <cassert>
#include <cmath>
#include <iostream>
#include <string>

using namespace usp_shelly_stage;

static const std::string kComplete =
    R"({"id":0,"a_voltage":216.7,"a_freq":50.01,"a_errors":[],)"
    R"("b_voltage":221.2,"b_freq":49.99,"b_errors":[],)"
    R"("c_voltage":225.4,"c_freq":50.0,"c_errors":[],"errors":[]})";

static std::string replace_once(std::string body,
                                const std::string &before,
                                const std::string &after) {
  const auto position = body.find(before);
  assert(position != std::string::npos);
  body.replace(position, before.size(), after);
  return body;
}

static void valid_whole_frame() {
  const auto frame = parse_3ct63_frame(kComplete);
  assert(frame.complete);
  for (int phase = 0; phase < 3; ++phase) {
    const auto sample = select_3ct63_phase(frame, phase);
    assert(sample.valid && std::isfinite(sample.voltage));
    assert(std::fabs(frame.phases[phase].frequency - 50.0f) < 0.03f);
  }
  assert(std::fabs(select_3ct63_phase(frame, 0).voltage -
                   216.7f) < 0.01f);
  assert(std::fabs(select_3ct63_phase(frame, 2).voltage -
                   225.4f) < 0.01f);
  assert(!select_3ct63_phase(frame, -1).valid);
  assert(!select_3ct63_phase(frame, 3).valid);
}

static void warning_does_not_hide_voltage() {
  auto flagged = replace_once(kComplete, "\"a_errors\":[]",
      "\"a_errors\":[],\"a_flags\":[\"undervoltage\"]");
  flagged = replace_once(flagged, "\"b_errors\":[]",
      "\"b_errors\":[],\"b_flags\":[\"overvoltage\"]");
  const auto frame = parse_3ct63_frame(flagged);
  assert(frame.complete);
  assert(frame.phases[0].warning && frame.phases[1].warning);
  assert(!frame.phases[2].warning);
  assert(select_3ct63_phase(frame, 0).warning);
  assert(select_3ct63_phase(frame, 1).warning);
  assert(!select_3ct63_phase(frame, 2).warning);
  assert(std::fabs(select_3ct63_phase(frame, 0).voltage -
                   216.7f) < 0.01f);
}

static void reject_phase_contamination() {
  for (const auto &body : {
      replace_once(kComplete, "\"b_voltage\":221.2", "\"b_voltage\":null"),
      replace_once(kComplete, "\"c_voltage\":225.4", "\"c_voltage\":0"),
      replace_once(kComplete, "\"a_voltage\":216.7", "\"a_voltage\":-1"),
      replace_once(kComplete, "\"b_freq\":49.99", "\"b_freq\":null"),
      replace_once(kComplete, "\"c_freq\":50.0", "\"c_freq\":0"),
      replace_once(kComplete, "\"a_freq\":50.01", "\"a_freq\":300"),
      replace_once(kComplete, "\"b_errors\":[]", "\"b_errors\":[\"fault\"]"),
      replace_once(kComplete, "\"errors\":[]", "\"errors\":[\"fault\"]"),
      replace_once(kComplete, "\"a_errors\":[]",
                   "\"a_errors\":[],\"a_flags\":true"),
      replace_once(kComplete, "\"b_errors\":[]",
                   "\"b_errors\":[],\"b_flags\":[42]"),
      replace_once(kComplete, "\"c_errors\":[]",
                   "\"c_errors\":[],\"c_flags\":[null]"),
  }) {
    const auto frame = parse_3ct63_frame(body);
    assert(!frame.complete);
    for (int phase = 0; phase < 3; ++phase)
      assert(!select_3ct63_phase(frame, phase).valid);
  }
}

static void reject_corrupt_or_wrong_rpc() {
  for (const auto &body : {
      std::string{},
      std::string{"[]"},
      std::string{R"({"id":0,"a_voltage":210})"},
      replace_once(kComplete, "\"id\":0", "\"id\":1"),
      replace_once(kComplete, "\"id\":0", "\"id\":true"),
      replace_once(kComplete, "\"b_voltage\":221.2",
                   "\"b_voltage\":221.2,\"b_voltage\":225.0"),
      replace_once(kComplete, "\"c_freq\":50.0", "\"c_freq\":\"50\""),
  }) {
    assert(!parse_3ct63_frame(body).complete);
  }
}

int main() {
  valid_whole_frame();
  warning_does_not_hide_voltage();
  reject_phase_contamination();
  reject_corrupt_or_wrong_rpc();
  std::cout << "SHELLY_3CT63_PHASE_FRAME_NATIVE=PASS "
            << "positive=2 invalid=18 alerts_preserved=1 selected_fallback=0 "
            << "physical_qualified=0\n";
}
