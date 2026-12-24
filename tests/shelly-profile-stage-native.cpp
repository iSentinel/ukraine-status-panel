#include "shelly_profile_stage.h"

#include <cassert>
#include <cmath>
#include <iostream>
#include <string>

using namespace usp_shelly_stage;

void validate_routing() {
  Settings em50{Model::PRO_EM50, Mode::EM1, "192.0.2.178",
                true, true, 1, -1};
  auto request = make_request(em50);
  assert(request.valid && request.rpc_path == "/rpc/EM1.GetStatus?id=1");
  em50.channel = 2;
  assert(!make_request(em50).valid);
  em50.channel = 0;
  em50.host_confirmed = false;
  assert(!make_request(em50).valid);
  em50.host_confirmed = true;
  em50.enabled = false;
  assert(!make_request(em50).valid);
}

void validate_triphase() {
  Settings three{Model::PRO_3EM, Mode::TRIPHASE, "shelly.local",
                 true, true, -1, 1};
  auto request = make_request(three);
  assert(request.valid && request.rpc_path == "/rpc/EM.GetStatus?id=0");
  assert(request.phase == 1 && request.profile == Profile::TRIPHASE);
  three.phase = 3;
  assert(!make_request(three).valid);
  three.phase = 1;
  three.channel = 0;
  assert(!make_request(three).valid);
  three.channel = -1;
  three.model = Model::PRO_3EM_3CT63;
  assert(!make_request(three).valid);
}

void validate_monophase_and_host() {
  Settings three{Model::PRO_3EM, Mode::EM1, "shelly.lan",
                 true, true, 2, -1};
  assert(make_request(three).valid);
  three.host = "192.0.2.178/rpc/EM.GetStatus?id=0";
  assert(!make_request(three).valid);
  three.host = "http://shelly";
  assert(!make_request(three).valid);
  three.host = "bad..host";
  assert(!make_request(three).valid);
  three.host = "";
  assert(!make_request(three).valid);
  three.host = "shelly.lan";
  three.model = Model::UNKNOWN;
  assert(!make_request(three).valid);
}

void validate_dns_label_boundaries() {
  for (const char *bad : {
      "-shelly.lan", "shelly-.lan", "shelly.-lan",
      "shelly.lan-", ".shelly.lan", "shelly.lan.",
      "shelly..lan", "shelly:80", "http://shelly.lan",
  }) {
    assert(!valid_host(bad));
    assert(!make_request(Settings{
        Model::PRO_EM50, Mode::EM1, bad, true, true, 0, -1}).valid);
  }
  assert(valid_host("shelly-pro-em50.lan"));
  assert(valid_host("192.0.2.178"));
  assert(!valid_host(std::string(65, 'a')));
}

void validate_freshness() {
  Settings setting{Model::PRO_3EM, Mode::TRIPHASE, "shelly.lan",
                   true, true, -1, 1};
  const Request request = make_request(setting);
  const std::string body = R"({"id":0,"b_voltage":217.2,"b_errors":[]})";
  const auto fresh = accept_sample(request, 200, true, true,
                                   11000, 10000, 10000, body);
  assert(fresh.valid && std::fabs(fresh.voltage - 217.2f) < 0.01f);
  assert(!accept_sample(request, 200, true, true,
                        22000, 10000, 10000, body).valid);
  assert(!accept_sample(request, 503, true, true,
                        11000, 10000, 10000, body).valid);
  assert(!accept_sample(request, 200, false, true,
                        11000, 10000, 10000, body).valid);
  assert(!accept_sample(request, 200, true, false,
                        11000, 10000, 10000, body).valid);
}

void validate_millis_rollover() {
  const auto request = make_request(Settings{
      Model::PRO_EM50, Mode::EM1, "192.0.2.178",
      true, true, 0, -1});
  const char *body = R"({"id":0,"voltage":211.5})";
  const auto fresh = accept_sample(request, 200, true, true,
                                   100, UINT32_MAX - 100, 1000, body);
  assert(fresh.valid);
  assert(!accept_sample(request, 200, true, true,
                        5000, UINT32_MAX - 100, 1000, body).valid);
}

int main() {
  validate_routing();
  validate_triphase();
  validate_monophase_and_host();
  validate_dns_label_boundaries();
  validate_freshness();
  validate_millis_rollover();
  std::cout << "SHELLY_ROUTING_STAGE=PASS profile phase freshness failclosed\n";
}
