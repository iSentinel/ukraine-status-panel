#include "shelly_shared_snapshot_stage.h"

#include <atomic>
#include <cassert>
#include <iostream>
#include <thread>

using namespace usp_shelly_stage;

struct FakeSource : ReadOnlyTransport {
  uint32_t current_time{1000};
  uint32_t monotonic_ms() const override { return current_time; }
  HttpReply get(const std::string &, uint16_t,
                const std::string &path) override {
    const auto body = path == "/rpc/Shelly.GetDeviceInfo"
        ? R"({"gen":2,"model":"SPEM-002CEBEU50","id":"shellyproem50-001122334455","mac":"001122334455"})"
        : R"({"id":0,"voltage":213.8})";
    return {200, true, false, body, current_time};
  }
};

CandidatePoller configured_poller(FakeSource &transport) {
  CandidatePoller poller;
  poller.configure({Model::PRO_EM50, Mode::EM1, "shelly.lan",
                    true, true, 0, -1}, 80,
      {"shellyproem50-001122334455", "001122334455", true});
  assert(poller.refresh(transport));
  return poller;
}

void check_live_expiry_and_invalidation() {
  FakeSource source;
  auto poller = configured_poller(source);
  SharedVoltage shared;
  const auto epoch = shared.generation();
  assert(shared.publish(poller, 1000, epoch));
  assert(shared_lcd(shared, 1001, 15000).text == "214V");
  const auto web = shared_web(shared, 1001, 15000);
  assert(web.available && web.text == "213.8 V");
  assert(shared_lcd(shared, 16001, 15000).text == "--");
  assert(!shared_web(shared, 16001, 15000).available);
  shared.invalidate();
  assert(!shared.publish(poller, 1000, epoch));
  assert(shared_lcd(shared, 1001, 15000).text == "--");
}

void check_epoch_wrap_and_age() {
  FakeSource source;
  source.current_time = 50;
  auto poller = configured_poller(source);
  SharedVoltage shared;
  assert(shared.publish(poller, 50, shared.generation()));
  assert(shared.read(52, 1000).valid);
  assert(!shared.read(2000, 1000).valid);
  assert(!shared.read(55, 0).valid);
  assert(!shared.read(55, 60001).valid);
}

void check_late_failure_does_not_clear_newer_sample() {
  FakeSource source;
  auto poller = configured_poller(source);
  SharedVoltage shared;
  const auto old_epoch = shared.generation();
  shared.invalidate();
  const auto new_epoch = shared.generation();
  assert(new_epoch != old_epoch);
  assert(shared.publish(poller, 1000, new_epoch));
  assert(!shared.clear_if_generation(old_epoch));
  assert(shared.read(1001, 15000).valid);
  assert(shared.clear_if_generation(new_epoch));
  assert(!shared.read(1001, 15000).valid);
}

void check_millis_rollover() {
  FakeSource source;
  source.current_time = UINT32_MAX - 20;
  auto poller = configured_poller(source);
  SharedVoltage shared;
  const auto epoch = shared.generation();
  assert(shared.publish(poller, source.current_time, epoch));
  assert(shared.read(15, 1000).valid);
  assert(!shared.read(1100, 1000).valid);
}

void check_concurrent_reader() {
  FakeSource source;
  auto poller = configured_poller(source);
  SharedVoltage shared;
  std::atomic<bool> running{true};
  std::thread producer([&] {
    for (int i = 0; i < 10000; ++i) {
      const auto epoch = shared.generation();
      shared.publish(poller, 1000, epoch);
      if (i % 9 == 0) shared.invalidate();
    }
    running.store(false);
  });
  while (running.load()) {
    const auto value = shared.read(1001, 15000);
    assert(!value.valid || (value.model == Model::PRO_EM50 &&
                             value.voltage == 213.8f));
  }
  producer.join();
  shared.invalidate();
  assert(!shared.read(1001, 15000).valid);
}

int main() {
  check_live_expiry_and_invalidation();
  check_epoch_wrap_and_age();
  check_concurrent_reader();
  check_millis_rollover();
  check_late_failure_does_not_clear_newer_sample();
  std::cout << "SHELLY_SHARED_SNAPSHOT=PASS epoch stale concurrent read\n";
}
