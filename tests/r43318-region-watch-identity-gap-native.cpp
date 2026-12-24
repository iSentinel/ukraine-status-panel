#include "usp_fullscreen_region_watch.h"

#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>

using usp_fullscreen_region_watch::Tracker;
using esphome::usp_neptun::ThreatPoint;

ThreatPoint point(uint32_t id, float longitude, uint32_t epoch) {
  ThreatPoint result{};
  result.id_hash = id;
  result.longitude = longitude;
  result.latitude = 50.0f;
  result.updated_epoch = epoch;
  return result;
}

int main() {
  const auto locate = [](const ThreatPoint &record) -> uint16_t {
    return record.longitude < 30.0f ? 14U : 9U;
  };
  Tracker stale;
  auto original = point(111, 29.2f, 100);
  stale.update(&original, 1, 1, 14, true, locate);
  stale.update(&original, 1, 1, 14, false, locate);
  auto restored = point(222, 29.3f, 200);
  auto next = stale.update(&restored, 1, 2, 14, true, locate);
  std::printf("R43318_AFTER_STALE objects=%u new=%u missing=%u "
              "moved=%u\n", next.objects, next.new_objects,
              next.missing, next.moved);
  Tracker duplicates;
  duplicates.update(&original, 1, 1, 14, true, locate);
  std::array<ThreatPoint, 2> ambiguous{{
      point(111, 29.7f, 200),
      point(111, 29.8f, 200),
  }};
  next = duplicates.update(ambiguous.data(), 2, 2, 14, true, locate);
  std::printf("R43318_DUPLICATE_ID objects=%u moved=%u "
              "new=%u entered=%u\n", next.objects,
              next.moved, next.new_objects, next.entered);
  return 0;
}
