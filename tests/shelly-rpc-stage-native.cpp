#include "shelly_rpc_stage.h"

#include <cassert>
#include <cmath>
#include <iostream>
#include <fstream>
#include <iterator>
#include <string>

using usp_shelly_stage::Profile;
using usp_shelly_stage::parse;

void verify_triphase() {
  const char *sample = R"({"id":0,"a_voltage":212.1,"b_voltage":214.2,"c_voltage":216.3,"a_errors":[],"b_errors":[],"c_errors":[]})";
  for (int phase = 0; phase < 3; ++phase) {
    auto reading = parse(sample, Profile::TRIPHASE, 0, phase);
    assert(reading.valid && std::fabs(reading.voltage - (212.1f + 2.1f * phase)) < 0.01f);
  }
  assert(!parse(sample, Profile::TRIPHASE, 0, -1).valid);
  assert(!parse(sample, Profile::TRIPHASE, 0, 3).valid);
  assert(!parse(sample, Profile::TRIPHASE, 1, 1).valid);
}

void verify_em1() {
  const char *sample = R"({"id":0,"voltage":213.6,"current":0,"act_power":0.0,"errors":[]})";
  auto reading = parse(sample, Profile::EM1, 0);
  assert(reading.valid && std::fabs(reading.voltage - 213.6f) < 0.01f);
  assert(!parse(sample, Profile::EM1, 1).valid);
  assert(!parse(sample, Profile::EM1, 0, 1).valid);
  assert(!parse(sample, Profile::EM1, -1).valid);
  assert(!parse(sample, Profile::EM1, 3).valid);
}

void verify_rejections() {
  const char *bad[] = {
    R"({"id":0,"b_voltage":null})",
    R"({"id":0,"b_voltage":"215"})",
    R"({"id":0,"b_voltage":false})",
    R"({"id":0,"b_voltage":-1})",
    R"({"id":0,"b_voltage":0})",
    R"({"id":true,"b_voltage":214})",
    R"({"id":0,"b_voltage":214,"b_errors":["out_of_range:voltage"]})",
    R"({"id":0,"b_voltage":214,"b_errors":"wrong"})",
    R"({"id":0,"b_voltage":214,"errors":["ct_type_not_set"]})",
    R"({"id":0,"a_voltage":213})",
    "not-json",
    R"({"id":0,"b_voltage":214,)"
  };
  for (const auto *data : bad) {
    assert(!parse(data, Profile::TRIPHASE, 0, 1).valid);
  }
  std::string oversized(2100, 'x');
  assert(!parse(oversized, Profile::TRIPHASE, 0, 1).valid);
}


void verify_duplicate_keys() {
  const char *ambiguous_em1[] = {
    R"({"id":0,"voltage":185.0,"voltage":221.8})",
    R"({"id":1,"id":0,"voltage":221.8})",
    R"({"id":0,"voltage":221.8,"extra":{"a":1,"a":2}})",
    R"({"id":0,"voltage":221.8,"errors":["unsafe"],"errors":[]})",
    R"({"id":0,"voltage":221.8,"name\u0000":"bad"})",
    R"({"id":0,"voltage":221.8,"vol\u0074age":222.0})",
    R"({"id":0,"voltage":221.8,"samples":[{"x":1,"x":2}]})",
    R"({"id":0,"voltage":221.8,"foo":0,"foo":1})",
  };
  for (const auto *body : ambiguous_em1)
    assert(!parse(body, Profile::EM1, 0).valid);
  const char *ambiguous_triphasic[] = {
    R"({"id":0,"b_voltage":180,"b_voltage":217})",
    R"({"id":0,"b_voltage":217,"b_errors":["bad"],"b_errors":[]})",
  };
  for (const auto *body : ambiguous_triphasic)
    assert(!parse(body, Profile::TRIPHASE, 0, 1).valid);
}

void verify_distinct_object_scopes() {
  const char *valid = R"({"id":0,"voltage":221.8,"a":{"x":1},"b":{"x":2}})";
  assert(parse(valid, Profile::EM1, 0).valid);
  const char *escaped_value =
      R"({"id":0,"voltage":221.8,"note":"\"voltage\":185"})";
  assert(parse(escaped_value, Profile::EM1, 0).valid);
  const char *distinct_array = R"({"id":0,"voltage":221.8,"samples":[{"x":1},{"x":2}]})";
  assert(parse(distinct_array, Profile::EM1, 0).valid);
}

void verify_saved_em1(const char *path) {
  std::ifstream stream(path);
  assert(stream.good());
  const std::string content((std::istreambuf_iterator<char>(stream)),
                            std::istreambuf_iterator<char>());
  const auto reading = parse(content, Profile::EM1, 0);
  assert(reading.valid && std::fabs(reading.voltage - 209.8f) < 0.01f);
}

int main(int argc, char **argv) {
  assert(argc == 2);
  verify_saved_em1(argv[1]);
  verify_triphase();
  verify_em1();
  verify_rejections();
  verify_duplicate_keys();
  verify_distinct_object_scopes();
  std::cout << "SHELLY_CPP_STAGE_PARSER=PASS triphase em1 rejections" << std::endl;
}
