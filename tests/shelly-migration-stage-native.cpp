#include "shelly_migration_stage.h"

#include <cassert>
#include <iostream>

using namespace usp_shelly_stage;

Identity em50() {
  return parse_identity(R"({"gen":2,"model":"SPEM-002CEBEU50"})");
}

void test_migration_never_polls_on_import() {
  const LegacySaved old{true, "192.0.2.178", true, 0};
  const auto preview = migrate_legacy_em50(old);
  assert(preview.host_preserved && preview.legacy_was_enabled);
  assert(preview.needs_review && !preview.safe_to_poll);
  assert(preview.settings.host == old.host);
  assert(!preview.settings.enabled && !preview.settings.host_confirmed);
  assert(!make_request(preview.settings).valid);
  const auto pending = confirm_legacy_em50(
      preview, em50(), "192.0.2.178", false);
  assert(pending.needs_review && !pending.safe_to_poll);
}

void test_explicit_host_matched_approval() {
  const auto preview = migrate_legacy_em50(
      {true, "192.0.2.178", true, 1});
  const auto accepted = confirm_legacy_em50(
      preview, em50(), "192.0.2.178", true);
  assert(!accepted.needs_review && accepted.safe_to_poll);
  assert(accepted.settings.enabled);
  assert(accepted.settings.host_confirmed);
  assert(make_request(accepted.settings).rpc_path ==
         "/rpc/EM1.GetStatus?id=1");
}

void test_reset_default_cannot_replace_saved_host() {
  const auto preview = migrate_legacy_em50(
      {true, "192.0.2.178", true, 0});
  const auto wrong = confirm_legacy_em50(
      preview, em50(), "192.0.2.179", true);
  assert(wrong.settings.host == "192.0.2.178");
  assert(!wrong.settings.enabled && !wrong.safe_to_poll);
  assert(!wrong.settings.host_confirmed && wrong.needs_review);
  const auto factory = migrate_legacy_em50({});
  assert(factory.settings.host.empty() && !factory.safe_to_poll);
  assert(!confirm_legacy_em50(
      factory, em50(), "192.0.2.179", true).safe_to_poll);
}

void test_wrong_device_and_saved_disabled() {
  const auto three = parse_identity(
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"triphase"})");
  const auto preview = migrate_legacy_em50(
      {true, "192.0.2.178", true, 0});
  assert(!confirm_legacy_em50(
      preview, three, "192.0.2.178", true).safe_to_poll);
  const auto disabled = migrate_legacy_em50(
      {true, "192.0.2.178", false, 0});
  const auto confirmed = confirm_legacy_em50(
      disabled, em50(), "192.0.2.178", true);
  assert(!confirmed.settings.enabled && !confirmed.safe_to_poll);
  assert(confirmed.settings.host_confirmed);
  assert(!confirmed.needs_review);
}

void test_invalid_legacy_never_activates() {
  for (const auto &host : {"http://wrong/rpc", "192.0.2.178:80"}) {
    const auto preview = migrate_legacy_em50({true, host, true, 0});
    assert(!preview.host_preserved && preview.settings.host.empty());
    assert(!confirm_legacy_em50(
        preview, em50(), host, true).safe_to_poll);
  }
  const auto bad = migrate_legacy_em50(
      {true, "192.0.2.178", true, 8});
  assert(!bad.host_preserved && !bad.safe_to_poll);
}

int main() {
  test_migration_never_polls_on_import();
  test_explicit_host_matched_approval();
  test_reset_default_cannot_replace_saved_host();
  test_wrong_device_and_saved_disabled();
  test_invalid_legacy_never_activates();
  std::cout << "SHELLY_MIGRATION_STAGE=PASS preview host-match explicit-only\n";
}
