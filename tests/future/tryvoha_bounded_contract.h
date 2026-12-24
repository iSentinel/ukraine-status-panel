#pragma once

// Original, future-only host contract. NOT linked into ESP32 firmware.
// TLS, timestamp parsing, slugs and JSON shape belong to a separate adapter.
#include "usp_alert_region_ids.h"

#include <array>
#include <cstddef>
#include <cstdint>

namespace usp_future_tryvoha {

constexpr std::size_t MAX_ALERTS = 300;
constexpr uint32_t FRESH_MS = 90000U;
constexpr uint8_t RED = 1;
constexpr uint8_t YELLOW = 2;
constexpr uint8_t WHOLE = 1;
constexpr uint8_t PARTIAL = 2;
constexpr uint16_t KYIV_CITY = 31;
constexpr uint16_t INVALID_REGION = 9999;

// A separate index preserves Kyiv city detail without altering the map.
struct Snapshot {
  std::array<uint8_t, 26> levels{};
  std::array<uint8_t, 26> whole{};
  // A zero alert mask with seen==0 means "not represented", not calm.
  std::array<uint8_t, 26> seen{};
  int64_t source_updated_s{};
  uint32_t received_ms{};
  uint16_t observed{};
  bool valid{};
  // No verified provider-wide region coverage is available yet.
  // Only a separate authenticated national schema verifier may set this.
  bool full_coverage_verified{};
};

inline int region_slot(uint16_t id) {
  if (id == KYIV_CITY) return 25;
  if (id == INVALID_REGION) return -1;
  for (std::size_t i = 0; i < 25; ++i) {
    if (usp_alert_rows::region_id_for_index(i) == id) return static_cast<int>(i);
  }
  return -1;
}

inline bool fresh(const Snapshot &frame, uint32_t now_ms) {
  return frame.valid && static_cast<uint32_t>(now_ms - frame.received_ms) < FRESH_MS;
}

// Source freshness is metadata, never an all-clear decision.
enum class Quality : uint8_t {
  NO_DATA = 0,
  FRESH = 1,
  GRACE = 2,
  STALE = 3
};

struct Diagnostics {
  const char *source_name{"tryvoha"};
  Quality quality{Quality::NO_DATA};
  uint32_t last_good_age_ms{};
  int64_t last_source_update_s{};
  bool has_snapshot{};
};

inline Diagnostics evaluate(const Snapshot &frame, bool last_poll_ok,
                            uint32_t now_ms) {
  Diagnostics result;
  if (!frame.valid) return result;
  result.has_snapshot = true;
  result.last_good_age_ms = static_cast<uint32_t>(now_ms - frame.received_ms);
  result.last_source_update_s = frame.source_updated_s;
  if (!fresh(frame, now_ms)) {
    result.quality = Quality::STALE;
  } else {
    result.quality = last_poll_ok ? Quality::FRESH : Quality::GRACE;
  }
  return result;
}

// Region status is explicit: unknown is not equivalent to calm.
struct RegionView {
  uint16_t region_id{};
  Quality quality{Quality::NO_DATA};
  uint8_t alert_bits{};
  uint8_t whole_bits{};
  uint32_t last_good_age_ms{};
  bool supported{};
  bool has_snapshot{};
  bool full_coverage_verified{};
  bool region_observed{};
};

inline RegionView select_region(const Snapshot &frame, uint16_t region_id,
                                bool last_poll_ok, uint32_t now_ms) {
  RegionView view;
  view.region_id = region_id;
  const int slot = region_slot(region_id);
  if (slot < 0) return view;
  view.supported = true;
  const auto diagnostic = evaluate(frame, last_poll_ok, now_ms);
  view.quality = diagnostic.quality;
  view.has_snapshot = diagnostic.has_snapshot;
  view.full_coverage_verified = frame.valid && frame.full_coverage_verified;
  view.last_good_age_ms = diagnostic.last_good_age_ms;
  if (view.has_snapshot) {
    const auto index = static_cast<std::size_t>(slot);
    view.alert_bits = frame.levels[index];
    view.whole_bits = frame.whole[index];
    view.region_observed = frame.seen[index] != 0;
  }
  return view;
}

// Caller must not present a missing or stale value as an official all-clear.
inline bool confirmed_clear(const RegionView &view) {
  return view.supported && view.has_snapshot
      && view.full_coverage_verified
      && view.quality == Quality::FRESH && view.alert_bits == 0;
}

// Only a complete batch can update the accepted snapshot.
class Builder {
 public:
  bool begin(std::size_t expected, int64_t updated_s, int64_t now_s) {
    scratch_ = Snapshot{};
    expected_ = expected;
    count_ = 0;
    failed_ = false;
    active_ = expected <= MAX_ALERTS && now_s >= 1700000000LL
        && updated_s >= 1700000000LL && updated_s <= now_s + 30
        && now_s - updated_s <= 180;
    if (active_) scratch_.source_updated_s = updated_s;
    return active_;
  }

  bool add(uint16_t id, uint8_t severity, uint8_t coverage) {
    const int slot = region_slot(id);
    if (!active_ || failed_ || count_ >= expected_ || slot < 0
        || (severity != RED && severity != YELLOW)
        || (coverage != WHOLE && coverage != PARTIAL)) {
      failed_ = true;
      return false;
    }
    const auto index = static_cast<std::size_t>(slot);
    scratch_.levels[index] |= severity;
    scratch_.seen[index] = 1;
    if (coverage == WHOLE) scratch_.whole[index] |= severity;
    ++count_;
    return true;
  }

  bool commit(Snapshot &accepted, uint32_t received_ms) {
    if (!active_ || failed_ || count_ != expected_) return false;
    scratch_.observed = static_cast<uint16_t>(count_);
    // Unverified partial data may only add, never erase, prior threats.
    // Keep scratch_.seen tied to the current poll, not old observations.
    if (accepted.valid && !scratch_.full_coverage_verified) {
      for (std::size_t i = 0; i < scratch_.levels.size(); ++i) {
        scratch_.levels[i] |= accepted.levels[i];
        scratch_.whole[i] |= accepted.whole[i];
      }
    }
    if (accepted.valid && accepted.source_updated_s > 0) {
      if (scratch_.source_updated_s < accepted.source_updated_s) return false;
      if (scratch_.source_updated_s == accepted.source_updated_s) {
        if (scratch_.levels != accepted.levels
            || scratch_.whole != accepted.whole
            || scratch_.seen != accepted.seen
            || scratch_.observed != accepted.observed) return false;
      }
    }
    scratch_.valid = true;
    scratch_.received_ms = received_ms;
    accepted = scratch_;
    active_ = false;
    return true;
  }

 private:
  Snapshot scratch_{};
  std::size_t expected_{};
  std::size_t count_{};
  bool active_{};
  bool failed_{};
};

static_assert(sizeof(Snapshot) <= 128, "Reference snapshot must be bounded");
}  // namespace usp_future_tryvoha
