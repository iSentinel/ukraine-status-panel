#include "shelly_device_pin_stage.h"

#include <cassert>
#include <iostream>
#include <string>

using namespace usp_shelly_stage;

const std::string kEm50 = R"({
  "id":"shellyproem50-aabbccddeeff","mac":"AABBCCDDEEFF",
  "model":"SPEM-002CEBEU50","gen":2,"profile":null
})";

DevicePin enrolled() {
  return {"shellyproem50-aabbccddeeff", "aabbccddeeff", true};
}

Migration preview() {
  return migrate_legacy_em50({true, "192.0.2.18", true, 0});
}

void test_exact_pin_and_host() {
  auto observed = parse_device_pin(kEm50);
  assert(observed.valid && observed.mac == "AABBCCDDEEFF");
  assert(matches_device_pin(enrolled(), observed));
  auto accepted = confirm_legacy_em50_with_pin(
      preview(), kEm50, "192.0.2.18", enrolled(), true);
  assert(accepted.safe_to_poll && !accepted.needs_review);
  assert(accepted.settings.host_confirmed);
  assert(make_request(accepted.settings).valid);
}

void test_wrong_pin_fails_closed() {
  const auto original = preview();
  auto bad = enrolled();
  bad.id = "shellyproem50-123456789012";
  assert(!confirm_legacy_em50_with_pin(
      original, kEm50, "192.0.2.18", bad, true).safe_to_poll);
  bad = enrolled();
  bad.mac = "123456789012";
  assert(!confirm_legacy_em50_with_pin(
      original, kEm50, "192.0.2.18", bad, true).safe_to_poll);
  bad = enrolled();
  bad.valid = false;
  assert(!confirm_legacy_em50_with_pin(
      original, kEm50, "192.0.2.18", bad, true).safe_to_poll);
  auto rejected = confirm_legacy_em50_with_pin(
      original, kEm50, "192.0.2.19", enrolled(), true);
  assert(!rejected.safe_to_poll && !rejected.settings.enabled);
  assert(!confirm_legacy_em50_with_pin(
      original, kEm50, "192.0.2.18", enrolled(), false).safe_to_poll);
}

void test_malformed_device_info() {
  for (const char *body : {
      R"({"gen":2,"model":"SPEM-002CEBEU50","mac":"AABBCCDDEEFF"})",
      R"({"gen":2,"model":"SPEM-002CEBEU50","id":"foo"})",
      R"({"gen":2,"model":"SPEM-002CEBEU50","id":true,"mac":"AABBCCDDEEFF"})",
      R"({"gen":2,"model":"SPEM-002CEBEU50","id":"foo","mac":"0000BAD"})",
      R"({"gen":3,"model":"SPEM-002CEBEU50","id":"foo","mac":"AABBCCDDEEFF"})",
      R"({"gen":2,"model":"SPEM-003CEBEU63","id":"foo","mac":"AABBCCDDEEFF"})",
  }) {
    assert(!parse_device_pin(body).valid);
    auto rejected = confirm_legacy_em50_with_pin(
        preview(), body, "192.0.2.18", enrolled(), true);
    assert(!rejected.safe_to_poll && !rejected.settings.host_confirmed);
  }
}

void test_revocation_even_for_existing_active_input() {
  auto active = confirm_legacy_em50_with_pin(
      preview(), kEm50, "192.0.2.18", enrolled(), true);
  assert(active.safe_to_poll);
  const auto changed = confirm_legacy_em50_with_pin(
      active, kEm50, "192.0.2.18",
      {"another-id", "AABBCCDDEEFF", true}, true);
  assert(!changed.settings.enabled && !changed.settings.host_confirmed);
  assert(!changed.safe_to_poll && changed.needs_review);
}

int main() {
  test_exact_pin_and_host();
  test_wrong_pin_fails_closed();
  test_malformed_device_info();
  test_revocation_even_for_existing_active_input();
  std::cout << "SHELLY_DEVICE_PIN_STAGE=PASS id_mac_host_owner_gate\n";
}
