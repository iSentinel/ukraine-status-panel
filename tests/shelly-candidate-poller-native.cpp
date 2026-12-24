#include "shelly_candidate_poller.h"

#include <cassert>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>

using namespace usp_shelly_stage;

struct FakeTransport : ReadOnlyTransport {
  std::vector<std::string> paths;
  uint32_t clock_ms{1000};
  bool advance_during_get{false};
  uint32_t monotonic_ms() const override { return clock_ms; }
  HttpReply identity{200, true, false,
      R"({"gen":2,"model":"SPEM-002CEBEU50","id":"shellyproem50-001122334455","mac":"001122334455"})", 1000};
  HttpReply reading{200, true, false,
      R"({"id":0,"voltage":216.2,"errors":[]})", 1000};

  HttpReply get(const std::string &, uint16_t,
                const std::string &path) override {
    paths.push_back(path);
    if (advance_during_get) clock_ms += 125;
    auto reply = path == "/rpc/Shelly.GetDeviceInfo" ? identity : reading;
    if (advance_during_get) reply.received_ms = clock_ms;
    return reply;
  }
};

Settings em50_settings() {
  return {Model::PRO_EM50, Mode::EM1, "192.0.2.178",
          true, true, 0, -1};
}

DevicePin em50_pin() {
  return {"shellyproem50-001122334455", "001122334455", true};
}

DevicePin pro3em_pin() {
  return {"shellypro3em-aabbccddeeff", "AABBCCDDEEFF", true};
}

void test_enrollment_required() {
  FakeTransport transport;
  CandidatePoller poller;
  poller.configure(em50_settings(), 80);
  assert(!poller.refresh(transport));
  assert(transport.paths.empty());
  poller.configure(em50_settings(), 80, em50_pin());
  assert(poller.refresh(transport));
  const auto prior = transport.paths.size();
  transport.identity.body = R"({"gen":2,"model":"SPEM-002CEBEU50",
    "id":"shellyproem50-deadbeefcafe","mac":"001122334455"})";
  assert(!poller.refresh(transport));
  assert(transport.paths.size() == prior + 1);
  assert(!poller.current(1001).valid);
}

void test_live_and_offline() {
  FakeTransport transport;
  CandidatePoller poller;
  poller.configure(em50_settings(), 80, em50_pin());
  assert(poller.refresh(transport));
  assert(transport.paths.size() == 2);
  assert(transport.paths[1] == "/rpc/EM1.GetStatus?id=0");
  assert(std::fabs(poller.current(1001).voltage - 216.2f) < 0.01f);
  transport.reading.connected = false;
  assert(!poller.refresh(transport));
  assert(!poller.current(2001).valid);
  transport.reading.connected = true;
  transport.reading.body = R"({"id":0,"voltage":218.4})";
  assert(poller.refresh(transport));
  assert(poller.current(2001).valid);
}

void test_identity_and_transport_gate() {
  FakeTransport transport;
  CandidatePoller poller;
  poller.configure(em50_settings(), 80, em50_pin());
  transport.identity.status = 401;
  assert(!poller.refresh(transport));
  assert(transport.paths.size() == 1);
  transport.identity.status = 200;
  transport.identity.overflow = true;
  assert(!poller.refresh(transport));
  transport.identity.overflow = false;
  transport.identity.body = R"({"gen":2,"model":"SPEM-003CEBEU"})";
  assert(!poller.refresh(transport));
  assert(!poller.current(1001).valid);
}

void test_reconfigure_fails_closed() {
  FakeTransport transport;
  CandidatePoller poller;
  poller.configure(em50_settings(), 80, em50_pin());
  assert(poller.refresh(transport));
  auto new_settings = em50_settings();
  new_settings.host = "shelly-replaced.local";
  poller.configure(new_settings, 80, em50_pin());
  assert(!poller.current(1001).valid);
  poller.disable();
  const auto before = transport.paths.size();
  assert(!poller.refresh(transport));
  assert(transport.paths.size() == before);
}

void test_triphase_and_age() {
  FakeTransport transport;
  transport.identity.body =
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"triphase","id":"shellypro3em-aabbccddeeff","mac":"AABBCCDDEEFF"})";
  transport.reading.body =
      R"({"id":0,"b_voltage":220.3,"b_errors":[]})";
  CandidatePoller poller;
  poller.configure({Model::PRO_3EM, Mode::TRIPHASE, "shelly.local",
                    true, true, -1, 1}, 80, pro3em_pin());
  assert(poller.refresh(transport));
  assert(transport.paths[1] == "/rpc/EM.GetStatus?id=0");
  assert(!poller.current(17001).valid);
  transport.clock_ms = 17001;
  transport.reading.received_ms = 500;
  assert(!poller.refresh(transport));
  assert(!poller.current(17002).valid);
}

void test_bad_voltage_and_overflow() {
  FakeTransport transport;
  CandidatePoller poller;
  poller.configure(em50_settings(), 80, em50_pin());
  assert(poller.refresh(transport));
  transport.reading.overflow = true;
  assert(!poller.refresh(transport));
  assert(!poller.current(1101).valid);
  transport.reading.overflow = false;
  transport.reading.body = R"({"id":0,"voltage":null})";
  assert(!poller.refresh(transport));
  assert(!poller.current(1201).valid);
  transport.reading.body = R"({"id":0,"voltage":210})";
  transport.reading.status = 503;
  assert(!poller.refresh(transport));
  assert(!poller.current(1301).valid);
  transport.reading.status = 200;
  assert(poller.refresh(transport));
}

void test_clock_progress_during_requests() {
  FakeTransport transport;
  transport.advance_during_get = true;
  CandidatePoller poller;
  poller.configure(em50_settings(), 80, em50_pin());
  assert(poller.refresh(transport));
  assert(transport.clock_ms == 1250);
  assert(poller.current(transport.clock_ms).valid);
  assert(!poller.current(transport.clock_ms + 15001).valid);
}

void test_device_swap_and_recovery() {
  FakeTransport transport;
  CandidatePoller poller;
  poller.configure(em50_settings(), 80, em50_pin());
  assert(poller.refresh(transport));
  assert(poller.current(1001).valid);
  auto prior = transport.paths.size();
  transport.identity.body = R"({"gen":2,"model":"SPEM-002CEBEU50",
    "id":"shellyproem50-ffffffffffff","mac":"FFFFFFFFFFFF"})";
  assert(!poller.refresh(transport));
  assert(transport.paths.size() == prior + 1);
  assert(!poller.current(1001).valid);
  assert(!poller.identity().verified);
  prior = transport.paths.size();
  transport.identity.connected = false;
  assert(!poller.refresh(transport));
  assert(transport.paths.size() == prior + 1);
  assert(!poller.current(1001).valid);
  transport.identity.connected = true;
  transport.identity.body = R"({"gen":2,"model":"SPEM-002CEBEU50",
    "id":"shellyproem50-001122334455","mac":"001122334455"})";
  transport.reading.body = R"({"id":0,"voltage":219.7})";
  transport.clock_ms = 1500;
  transport.identity.received_ms = 1500;
  transport.reading.received_ms = 1500;
  assert(poller.refresh(transport));
  assert(std::fabs(poller.current(1501).voltage - 219.7f) < 0.01f);
  poller.disable();
  prior = transport.paths.size();
  assert(!poller.refresh(transport));
  assert(transport.paths.size() == prior);
  assert(!poller.current(1501).valid);
}

void test_unknown_model_and_unconfigured() {
  FakeTransport transport;
  CandidatePoller poller;
  Settings empty{};
  poller.configure(empty, 80);
  assert(!poller.refresh(transport));
  assert(transport.paths.empty());
  poller.configure(em50_settings(), 0, em50_pin());
  assert(!poller.refresh(transport));
  assert(transport.paths.empty());
  poller.configure(em50_settings(), 80, em50_pin());
  transport.identity.body =
      R"({"gen":2,"model":"SPEM-003CEBEU63","profile":"triphase"})";
  assert(!poller.refresh(transport));
  assert(!poller.current(1001).valid);
}

int main() {
  test_enrollment_required();
  test_live_and_offline();
  test_identity_and_transport_gate();
  test_reconfigure_fails_closed();
  test_triphase_and_age();
  test_bad_voltage_and_overflow();
  test_unknown_model_and_unconfigured();
  test_device_swap_and_recovery();
  test_clock_progress_during_requests();
  std::cout << "SHELLY_POLLER_STAGE=PASS identity rpc failclosed recovery\n";
}
