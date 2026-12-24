#include "shelly_presentation_stage.h"

#include <cassert>
#include <iostream>
#include <string>

using namespace usp_shelly_stage;

struct DisplayTransport : ReadOnlyTransport {
  uint32_t clock{1000};
  bool connected{true};
  std::string identity{R"({"gen":2,"model":"SPEM-002CEBEU50","id":"shellyproem50-001122334455","mac":"001122334455"})"};
  std::string reading{R"({"id":0,"voltage":213.8,"errors":[]})"};

  uint32_t monotonic_ms() const override { return clock; }
  HttpReply get(const std::string &, uint16_t,
                const std::string &path) override {
    return {connected ? 200 : 503, connected, false, path ==
        "/rpc/Shelly.GetDeviceInfo" ? identity : reading, clock};
  }
};

void verify_em50_display() {
  DisplayTransport server;
  CandidatePoller monitor;
  monitor.configure({Model::PRO_EM50, Mode::EM1, "shelly.lan",
                     true, true, 0, -1}, 80,
      {"shellyproem50-001122334455", "001122334455", true});
  assert(monitor.refresh(server));
  assert(candidate_lcd(monitor, 1000).text == "214V");
  const auto web = candidate_web(monitor, 1000);
  assert(web.available && web.text == "213.8 V");
  assert(web.model == "Shelly Pro EM-50");
  assert(candidate_lcd(monitor, 17000).text == "--");
  assert(!candidate_web(monitor, 17000).available);
}

void verify_offline_and_recovery() {
  DisplayTransport server;
  CandidatePoller monitor;
  monitor.configure({Model::PRO_EM50, Mode::EM1, "shelly.lan",
                     true, true, 0, -1}, 80,
      {"shellyproem50-001122334455", "001122334455", true});
  assert(monitor.refresh(server));
  server.connected = false;
  assert(!monitor.refresh(server));
  assert(candidate_lcd(monitor, 1001).text == "--");
  assert(candidate_web(monitor, 1001).text == "--");
  server.connected = true;
  server.clock = 2000;
  server.reading = R"({"id":0,"voltage":216.7})";
  assert(monitor.refresh(server));
  assert(candidate_lcd(monitor, 2001).text == "217V");
}

void verify_triphase_and_switch() {
  DisplayTransport server;
  server.identity = R"({"gen":2,"model":"SPEM-003CEBEU","profile":"triphase","id":"shellypro3em-aabbccddeeff","mac":"AABBCCDDEEFF"})";
  server.reading = R"({"id":0,"b_voltage":220.3,"b_errors":[]})";
  CandidatePoller monitor;
  monitor.configure({Model::PRO_3EM, Mode::TRIPHASE, "shelly.lan",
                     true, true, -1, 1}, 80,
      {"shellypro3em-aabbccddeeff", "AABBCCDDEEFF", true});
  assert(monitor.refresh(server));
  assert(candidate_lcd(monitor, 1000).text == "220V");
  assert(candidate_web(monitor, 1000).model == "Shelly Pro 3EM");
  monitor.configure({Model::PRO_3EM, Mode::TRIPHASE, "shelly.lan",
                     true, true, -1, 2}, 80,
      {"shellypro3em-aabbccddeeff", "AABBCCDDEEFF", true});
  assert(candidate_lcd(monitor, 1001).text == "--");
  assert(!monitor.refresh(server));
  assert(!candidate_web(monitor, 1002).available);
}

int main() {
  verify_em50_display();
  verify_offline_and_recovery();
  verify_triphase_and_switch();
  std::cout << "SHELLY_PRESENTATION_STAGE=PASS lcd web offline recovery\n";
}
