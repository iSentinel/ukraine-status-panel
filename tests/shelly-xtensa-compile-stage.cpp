#include "shelly_idf_transport_stage.h"
#include "shelly_presentation_stage.h"
#include "shelly_shared_snapshot_stage.h"
#include "shelly_migration_stage.h"
#include "shelly_device_pin_stage.h"

#include <type_traits>

using namespace usp_shelly_stage;

static_assert(std::is_base_of<ReadOnlyTransport, IdfReadOnlyTransport>::value);
static_assert(std::is_base_of<ReadOnlyTransport, IdfReadOnlyTransport>::value,
              "Read-only transport contract must remain implemented");

int shelly_candidate_target_syntax_only(uint32_t (*clock_ms)()) {
  IdfReadOnlyTransport transport(clock_ms);
  CandidatePoller poller;
  poller.configure(Settings{}, 80);
  const auto valid = poller.refresh(transport);
  const auto header = candidate_lcd(poller, 0);
  const auto web = candidate_web(poller, 0);
  SharedVoltage shared;
  const auto epoch = shared.generation();
  const auto published = shared.publish(poller, 0, epoch);
  const auto lcd_safe = shared_lcd(shared, 0, 15000);
  const auto web_safe = shared_web(shared, 0, 15000);
  const LegacySaved persisted{true, "192.0.2.18", true, 0};
  const Migration preview = migrate_legacy_em50(persisted);
  const Migration pending = confirm_legacy_em50(
      preview, Identity{}, "192.0.2.19", false);
  const DevicePin enrolled{"shellyproem50-aabbccddeeff",
                           "AABBCCDDEEFF", true};
  const Migration pinned_rejected = confirm_legacy_em50_with_pin(
      preview, R"({"id":"wrong","mac":"AABBCCDDEEFF","gen":2,
      "model":"SPEM-002CEBEU50"})", "192.0.2.18", enrolled, true);
  return valid && published && !header.text.empty() &&
      web.available && !lcd_safe.text.empty() && web_safe.available &&
      !pending.safe_to_poll && !pinned_rejected.safe_to_poll ? 1 : 0;
}
