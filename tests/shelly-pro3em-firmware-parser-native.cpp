#include <cassert>
#include <cmath>
#include <iostream>
#include <string>

const std::string kLive =
    R"({"id":0,"a_voltage":215.4,"a_freq":50.0,"a_current":0.015,)"
    R"("a_act_power":0.0,"b_voltage":220.7,"b_freq":50.0,)"
    R"("b_current":0.016,"b_act_power":0.0,"c_voltage":209.1,)"
    R"("c_freq":50.0,"c_current":0.014,"c_act_power":0.0})";

static std::string change(const std::string &text,
                          const std::string &old,
                          const std::string &replacement) {
  auto data = text;
  const auto index = data.find(old);
  assert(index != std::string::npos);
  data.replace(index, old.size(), replacement);
  return data;
}

static bool accepted(const std::string &body) {
  std::array<EmPhase, 3> frames{};
  if (!parse_three_phase(body, &frames)) return false;
  return frames[0].valid && frames[1].valid && frames[2].valid;
}

static void valid_live_shape() {
  std::array<EmPhase, 3> frames{};
  assert(parse_three_phase(kLive, &frames));
  assert(std::fabs(frames[0].voltage - 215.4f) < 0.01f);
  assert(std::fabs(frames[1].voltage - 220.7f) < 0.01f);
  assert(std::fabs(frames[2].voltage - 209.1f) < 0.01f);
  assert(!frames[0].warning);
  assert(!frames[1].warning);
  assert(!frames[2].warning);
  assert(verified_identity(R"({"model":"SPEM-003CEBEU63","gen":2})"));
}

static void warning_keeps_volts() {
  const auto body = change(kLive, R"("b_current":0.016)",
                           R"("b_current":0.016,"b_flags":["undervoltage"])");
  std::array<EmPhase, 3> frames{};
  assert(parse_three_phase(body, &frames));
  assert(frames[1].warning && frames[1].valid);
  assert(frames[1].voltage > 0.0f);
  assert(!frames[0].warning);
}

static void corrupt_phase_rejected() {
  const std::string errors[] = {
      change(kLive, R"("b_voltage":220.7)",
             R"("b_voltage":220.7,"b_voltage":222.2)"),
      change(kLive, R"("b_voltage":220.7)", R"("b_voltage":null)"),
      change(kLive, R"("c_voltage":209.1)", R"("c_voltage":0)"),
      change(kLive, R"("b_freq":50.0)", R"("b_freq":0)"),
      change(kLive, R"("a_current":0.015)", R"("a_current":-5)"),
      change(kLive, R"("c_act_power":0.0)", R"("c_act_power":"zero")"),
      change(kLive, R"("a_current":0.015)",
             R"("a_current":0.015,"a_errors":["fault"])"),
      change(kLive, R"("b_current":0.016)",
             R"("b_current":0.016,"b_flags":[42])"),
      change(kLive, R"("id":0)", R"("id":1)"),
      change(kLive, R"("id":0)", R"("id":true)"),
      std::string{"["},
  };
  for (const auto &body : errors) assert(!accepted(body));
}

static void wrong_model_rejected() {
  assert(!verified_identity(R"({"model":"SPEM-002CEBEU50","gen":2})"));
  assert(!verified_identity(R"({"model":"SPEM-003CEBEU63","gen":1})"));
  assert(!verified_identity(R"({"model":"SPEM-003CEBEU63","gen":true})"));
  assert(!verified_identity(
      R"({"model":"SPEM-003CEBEU63","gen":2,"gen":2})"));
}

int main() {
  valid_live_shape();
  warning_keeps_volts();
  corrupt_phase_rejected();
  wrong_model_rejected();
  std::cout << "PRO3EM_ACTUAL_FIRMWARE_PARSER_NATIVE=PASS "
               "valid=2 negative=15 original_source_extracted=1\n";
}
