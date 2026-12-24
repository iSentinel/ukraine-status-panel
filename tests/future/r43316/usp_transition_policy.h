#pragma once

#include <cstdint>

namespace usp_transition_policy {

enum class Preference : uint8_t {
  NONE,
  SHORT,
};

struct Settings {
  Preference preference = Preference::NONE;
  bool reduced_motion = true;
};

struct Evidence {
  bool dma_flicker_accepted = false;
  bool physical_visual_accepted = false;
  bool map_cache_preserved = false;
  bool artwork_cache_preserved = false;
  bool touch_latency_accepted = false;
  uint16_t measured_budget_ms = 0;
};

struct Decision {
  bool animate = false;
  uint16_t duration_ms = 0;
};

/** Require all physical evidence before allowing a transition. */
constexpr bool gate(const Evidence &evidence) {
  return evidence.dma_flicker_accepted &&
         evidence.physical_visual_accepted &&
         evidence.map_cache_preserved &&
         evidence.artwork_cache_preserved &&
         evidence.touch_latency_accepted &&
         evidence.measured_budget_ms > 0;
}

/** Fail closed: no visual transition unless measurements support it. */
constexpr Decision choose(const Settings &settings,
                          const Evidence &evidence) {
  if (settings.preference != Preference::SHORT ||
      settings.reduced_motion || !gate(evidence)) {
    return {};
  }
  constexpr uint16_t MAX_SHORT_MS = 160;
  return {true, evidence.measured_budget_ms < MAX_SHORT_MS
                    ? evidence.measured_budget_ms : MAX_SHORT_MS};
}

/** The existing instantaneous route remains the default for every page. */
constexpr Settings defaults() { return {}; }

}  // namespace usp_transition_policy
