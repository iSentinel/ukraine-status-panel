// Shelly Pro 3EM parser checks: every phase is judged on its own.
#include <cassert>
#include <cstdio>

/** One phase of a Shelly answer with the given voltage and frequency. */
static std::string phase(const char *name, const char *volts, const char *freq,
                         const char *extra = "") {
  const std::string id(name);
  return ",\"" + id + "_voltage\":" + volts + ",\"" + id + "_freq\":" + freq +
         ",\"" + id + "_current\":0.1,\"" + id + "_act_power\":5.0" + extra;
}

static std::string body(const std::string &phases) {
  return "{\"id\":0" + phases + "}";
}

static const std::string A = phase("a", "220.1", "50.0");
static const std::string B = phase("b", "221.1", "50.0");
static const std::string C = phase("c", "222.1", "50.0");

/** Parse and return the readings; the caller states if it must succeed. */
static std::array<EmPhase, 3> read(const std::string &text, bool accepted) {
  std::array<EmPhase, 3> result{};
  assert(parse_three_phase(text, &result) == accepted);
  return result;
}

static void partial_phases() {
  auto all = read(body(A + B + C), true);
  assert(all[0].valid && all[1].valid && all[2].valid && !all[0].warning);
  for (const char *freq : {"0", "null", "50.0"}) {
    auto dead = read(body(A + phase("b", "0", freq) + C), true);
    assert(dead[0].valid && dead[1].valid && dead[2].valid);
    assert(dead[1].voltage == 0);
  }
  auto missing = read(body(A + C), true);
  assert(missing[0].valid && !missing[1].valid && missing[2].valid);
  auto null_volts = read(body(A + phase("b", "null", "50.0") + C), true);
  assert(!null_volts[1].valid && !null_volts[1].meter_error);
  auto fault = read(body(A + phase("b", "220", "50.0",
      ",\"b_errors\":[\"out_of_range:voltage\"]") + C), true);
  assert(!fault[1].valid && fault[1].meter_error && fault[2].valid);
  auto strange = read(body(A + phase("b", "220", "0") + C), true);
  assert(!strange[1].valid && strange[0].valid);
}

static void device_errors() {
  auto order = read(body(A + B + C + ",\"errors\":[\"phase_sequence\"]"), true);
  assert(order[0].valid && order[0].warning);
  read(body(A + B + C + ",\"errors\":[\"ct_type_not_set\"]"), false);
  read(body(A + B + C + ",\"errors\":[\"power_meter_failure\"]"), false);
  read(body(A + B + C + ",\"errors\":\"phase_sequence\""), false);
}

static void rejected() {
  read(body(""), false);
  read(body(phase("a", "null", "0")), false);
  read(body(A + A), false);  // Duplicate keys.
  read("{\"id\":1" + A + "}", false);
  read("{", false);
  assert(!verified_identity(R"({"model":"SPEM-002CEBEU50","gen":2})"));
  assert(verified_identity(R"({"model":"SPEM-003CEBEU63","gen":2})"));
}

/** Only "power was switched on" counts as the end of a power cut. */
static void meter_start() {
  bool by_power = false;
  uint32_t seconds = 0;
  assert(parse_start(R"({"uptime":612,"reset_reason":1,"alt":{}})", &by_power, &seconds));
  assert(by_power && seconds == 612);
  assert(parse_start(R"({"uptime":5,"reset_reason":3})", &by_power, &seconds));
  assert(!by_power && seconds == 5);
  for (const char *text : {"", "{}", "{", R"({"uptime":5})", R"({"uptime":-5,"reset_reason":1})",
                           R"({"uptime":"5","reset_reason":1})"})
    assert(!parse_start(text, &by_power, &seconds));
}

/** The meter is looked up later only by a name it gave itself. */
static void meter_name() {
  assert(meter_name_from(R"({"id":"shellypro3em-0123456789ab","gen":2})") ==
         "shellypro3em-0123456789ab");
  for (const char *text : {"", "{}", R"({"id":7})", R"({"id":"router"})"})
    assert(meter_name_from(text).empty());
}

int main() {
  meter_name();
  partial_phases();
  device_errors();
  rejected();
  meter_start();
  std::puts("FIRST_STAGE481_PARSER=PASS");
}
