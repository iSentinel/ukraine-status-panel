#include "shelly_presentation_stage.h"

#include <cassert>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>

using namespace usp_shelly_stage;

struct OfflineTransport : ReadOnlyTransport {
  std::vector<std::string> paths;
  uint32_t tick{1000};
  std::string info{
      R"({"gen":2,"model":"SPEM-002CEBEU50",)"
      R"("id":"shellyproem50-001122334455","mac":"001122334455"})"};
  std::string status{R"({"id":0,"voltage":220.8,"errors":[]})"};

  uint32_t monotonic_ms() const override { return tick; }

  HttpReply get(const std::string &, uint16_t,
                const std::string &path) override {
    paths.push_back(path);
    return {200, true, false, path == "/rpc/Shelly.GetDeviceInfo"
                ? info : status, tick};
  }
};

DevicePin old_pin() {
  return {"shellyproem50-001122334455", "001122334455", true};
}

Settings old_meter() {
  return {Model::PRO_EM50, Mode::EM1, "192.0.2.10",
          true, true, 0, -1};
}

Settings unconfigured_3ct63() {
  return {Model::PRO_3EM_3CT63, Mode::TRIPHASE, "",
          false, false, -1, 0};
}

void unavailable(const CandidatePoller &poller, uint32_t now) {
  const auto sample = poller.current(now);
  assert(!sample.valid);
  assert(std::isnan(sample.voltage));
  assert(candidate_lcd(poller, now).text == "--");
  const auto web = candidate_web(poller, now);
  assert(!web.available && web.text == "--");
}

void no_address_no_requests() {
  OfflineTransport net;
  CandidatePoller monitor;
  monitor.configure(unconfigured_3ct63(), 80);
  for (uint32_t i = 0; i < 100; ++i) {
    assert(!monitor.refresh(net));
    unavailable(monitor, i * 100);
  }
  assert(net.paths.empty());
}

void never_reuse_old_meter_cache() {
  OfflineTransport net;
  CandidatePoller monitor;
  monitor.configure(old_meter(), 80, old_pin());
  assert(monitor.refresh(net));
  assert(net.paths.size() == 2);
  assert(monitor.current(1001).valid);
  assert(candidate_web(monitor, 1001).text == "220.8 V");
  const auto before = net.paths.size();
  monitor.configure(unconfigured_3ct63(), 80, old_pin());
  unavailable(monitor, 1001);
  assert(!monitor.refresh(net));
  assert(net.paths.size() == before);
}

void no_ip_or_approval_fail_closed() {
  OfflineTransport net;
  CandidatePoller monitor;
  auto setting = unconfigured_3ct63();
  setting.enabled = true;
  setting.host = "192.0.2.10";  // Must not reuse old host without owner.
  monitor.configure(setting, 80, old_pin());
  assert(!monitor.refresh(net));
  unavailable(monitor, 1001);
  assert(net.paths.empty());
  setting.host_confirmed = true;
  setting.host = "";
  monitor.configure(setting, 80, old_pin());
  assert(!monitor.refresh(net));
  assert(net.paths.empty());
  unavailable(monitor, 1001);
}

void unqualified_profile_stays_blocked() {
  const auto original = unconfigured_3ct63();
  for (int phase = 0; phase < 3; ++phase) {
    auto candidate = original;
    candidate.host = "192.0.2.60";
    candidate.enabled = true;
    candidate.host_confirmed = true;
    candidate.phase = phase;
    assert(!make_request(candidate).valid);
    assert(!verified_request({Model::PRO_3EM_3CT63,
                              Mode::TRIPHASE, true}, candidate).valid);
  }
  const auto identity = parse_identity(
      R"({"gen":2,"model":"SPEM-003CEBEU63","profile":"triphase"})");
  assert(identity.model == Model::PRO_3EM_3CT63);
  assert(!identity.verified);
}

void old_meter_identity_not_new_enrollment() {
  OfflineTransport net;
  CandidatePoller monitor;
  auto setting = unconfigured_3ct63();
  setting.host = "192.0.2.60";
  setting.enabled = true;
  setting.host_confirmed = true;
  monitor.configure(setting, 80, old_pin());
  assert(!monitor.refresh(net));
  assert(net.paths.size() == 1);  // Read-only identity only.
  assert(net.paths.front() == "/rpc/Shelly.GetDeviceInfo");
  unavailable(monitor, 1001);
}

int main() {
  no_address_no_requests();
  never_reuse_old_meter_cache();
  no_ip_or_approval_fail_closed();
  unqualified_profile_stays_blocked();
  old_meter_identity_not_new_enrollment();
  std::cout << "SHELLY_3CT63_NO_IP_CPP=PASS cases=5 "
               "empty_ip_requests=0 old_cache_not_used=1 "
               "physical_model_unqualified=1\n";
}
