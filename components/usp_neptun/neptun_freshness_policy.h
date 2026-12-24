#pragma once
#include "neptun_threat_point.h"
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <ctime>

namespace esphome::usp_neptun {

// Keep transport receipt, source generation and position times distinct.
static constexpr uint32_t THREAT_TRUSTED_CLOCK_MIN = 1704067200U;
static constexpr uint32_t THREAT_SOURCE_MAX_AGE_SECONDS = 300U;
static constexpr uint32_t THREAT_FUTURE_SKEW_SECONDS = 90U;

/** Return zero until system wall time can represent a plausible UTC epoch. */
inline uint32_t threat_now_epoch() {
  const auto now = std::time(nullptr);
  if (now < static_cast<std::time_t>(THREAT_TRUSTED_CLOCK_MIN) ||
      static_cast<uint64_t>(now) > UINT32_MAX) return 0;
  return static_cast<uint32_t>(now);
}

/** Accept bounded age and small future clock skew; never trust receipt alone. */
inline bool threat_epoch_fresh(uint32_t now, uint32_t observed,
                               uint32_t max_age) {
  if (now < THREAT_TRUSTED_CLOCK_MIN ||
      observed < THREAT_TRUSTED_CLOCK_MIN) return false;
  return observed > now ? observed - now <= THREAT_FUTURE_SKEW_SECONDS
                        : now - observed <= max_age;
}

/** A fresh network fetch cannot roll back a previously accepted source epoch. */
inline bool threat_source_acceptable(uint32_t now, uint32_t source,
                                     uint32_t previous) {
  if (!threat_epoch_fresh(now, source, THREAT_SOURCE_MAX_AGE_SECONDS))
    return false;
  return previous == 0 || source >= previous;
}

/** Keep the original alert counters; mask untrusted or aged threat positions. */
template<class Snapshot>
void filter_threat_snapshot(Snapshot &snapshot, uint32_t now) {
  if (!threat_epoch_fresh(
          now, snapshot.threat_server_epoch, THREAT_SOURCE_MAX_AGE_SECONDS)) {
    snapshot.valid = false;
    snapshot.threat_point_count = 0;
    return;
  }
  size_t count = 0;
  const size_t input = std::min<size_t>(
      snapshot.threat_point_count, THREAT_POINT_CAPACITY);
  for (size_t index = 0; index < input; ++index) {
    const auto &point = snapshot.threat_points[index];
    if (!threat_epoch_fresh(now, point.updated_epoch,
                            THREAT_POINT_TTL_SECONDS)) continue;
    snapshot.threat_points[count++] = point;
  }
  snapshot.threat_point_count = static_cast<uint16_t>(count);
  for (size_t index = count; index < THREAT_POINT_CAPACITY; ++index)
    snapshot.threat_points[index] = {};
}

}  // namespace esphome::usp_neptun
