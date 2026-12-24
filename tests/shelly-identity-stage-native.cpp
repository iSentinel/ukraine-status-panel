#include "shelly_identity_stage.h"

#include <cassert>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>

using namespace usp_shelly_stage;

void verify_em50() {
  const auto info = parse_identity(
      R"({"gen":2,"model":"SPEM-002CEBEU50","profile":null})");
  assert(info.verified && info.model == Model::PRO_EM50);
  auto request = verified_request(info, Settings{
      Model::PRO_EM50, Mode::EM1, "192.0.2.178",
      true, true, 0, -1});
  assert(request.valid);
  assert(request.rpc_path == "/rpc/EM1.GetStatus?id=0");
  assert(!verified_request(info, Settings{
      Model::PRO_3EM, Mode::EM1, "shelly.lan",
      true, true, 0, -1}).valid);
}

void verify_pro3em() {
  const auto three = parse_identity(
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"triphase"})");
  assert(three.verified && three.mode == Mode::TRIPHASE);
  auto request = verified_request(three, Settings{
      Model::PRO_3EM, Mode::TRIPHASE, "shelly.lan",
      true, true, -1, 2});
  assert(request.valid && request.rpc_path == "/rpc/EM.GetStatus?id=0");
  assert(!verified_request(three, Settings{
      Model::PRO_3EM, Mode::EM1, "shelly.lan",
      true, true, 2, -1}).valid);
  const auto mono = parse_identity(
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"monophase"})");
  assert(mono.verified && mono.mode == Mode::EM1);
  request = verified_request(mono, Settings{
      Model::PRO_3EM, Mode::EM1, "shelly.lan",
      true, true, 2, -1});
  assert(request.valid && request.rpc_path == "/rpc/EM1.GetStatus?id=2");
}

void verify_rejections() {
  const char *invalid[] = {
      R"({"gen":2,"model":"SPEM-003CEBEU"})",
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"unknown"})",
      R"({"gen":2,"model":"SPEM-002CEBEU50","profile":"triphase"})",
      R"({"gen":3,"model":"SPEM-002CEBEU50"})",
      R"({"gen":true,"model":"SPEM-002CEBEU50"})",
      R"({"gen":2,"model":"unknown","profile":"triphase"})",
      R"({"gen":2,"model":"SPEM-003CEBEU63","profile":"triphase"})",
      "broken",
  };
  for (const char *value : invalid) {
    const auto identity = parse_identity(value);
    assert(!identity.verified);
  }
}

void verify_real_fixture(const char *name) {
  std::ifstream file(name);
  assert(file.good());
  const std::string data((std::istreambuf_iterator<char>(file)),
                         std::istreambuf_iterator<char>());
  const auto device = parse_identity(data);
  assert(device.verified && device.model == Model::PRO_EM50);
}

int main(int argc, char **argv) {
  assert(argc == 2);
  verify_em50();
  verify_pro3em();
  verify_rejections();
  verify_real_fixture(argv[1]);
  std::cout << "SHELLY_IDENTITY_NATIVE=PASS EM50 3EM strict profile\n";
}
