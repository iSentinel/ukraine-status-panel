#include "usp_fullscreen_region_watch.h"
#include <array>
#include <cassert>
#include <cstdio>
using namespace usp_fullscreen_region_watch;
using esphome::usp_neptun::ThreatPoint;
using esphome::usp_neptun::ThreatPointKind;

ThreatPoint sample(uint32_t id, float lat, float lon, uint32_t epoch) {
  ThreatPoint p{};
  p.id_hash = id;
  p.latitude = lat;
  p.longitude = lon;
  p.updated_epoch = epoch;
  p.kind = ThreatPointKind::UAV;
  return p;
}

int main() {
  Tracker tracker;
  // Test locator stands in for the production mask pixel hit test.
  const auto locate = [](const ThreatPoint &p) -> uint16_t {
    return p.longitude < 30.0f ? 14U : 9U;
  };
  std::array<ThreatPoint, 3> points{{
      sample(101, 50.0f, 29.2f, 100),
      sample(102, 50.1f, 31.0f, 100),
      sample(103, 49.0f, 29.4f, 100),
  }};
  auto r = tracker.update(points.data(), 3, 1, 14, true, locate);
  assert(r.objects == 2 && !r.entered && !r.moved && !r.new_objects);
  // Same generation must not report synthetic movement.
  points[0].longitude = 29.9f;
  r = tracker.update(points.data(), 3, 1, 14, true, locate);
  assert(r.objects == 2 && !r.moved);
  // Reordered identifiers preserve previous observations.
  std::array<ThreatPoint, 3> reordered{{
      sample(103, 49.0f, 29.4f, 100),
      sample(102, 50.1f, 29.0f, 110),
      sample(101, 50.0f, 29.3f, 110),
  }};
  r = tracker.update(reordered.data(), 3, 2, 14, true, locate);
  assert(r.objects == 3 && r.entered == 1 && r.moved == 1);
  reordered[0].longitude = 31.1f;
  r = tracker.update(reordered.data(), 3, 3, 14, true, locate);
  assert(r.left == 1 && r.objects == 2);
  r = tracker.update(reordered.data(), 3, 3, 14, false, locate);
  assert(!r.available);
  r = tracker.update(reordered.data(), 3, 3, 14, true, locate);
  assert(r.available && r.objects == 2 && !r.entered);
  // Selecting a different area resets transition counters, not object IDs.
  r = tracker.update(reordered.data(), 3, 3, 9, true, locate);
  assert(r.objects == 1 && !r.entered && !r.moved);
  reordered[1].longitude = 30.0f;
  r = tracker.update(reordered.data() + 1, 1, 4, 9, true, locate);
  assert(r.missing == 1 && r.objects == 1);
  tracker.reset();
  std::array<ThreatPoint, 2> unknown{{
      sample(0, 50.0f, 29.5f, 100),
      sample(210, 50.0f, 29.8f, 100),
  }};
  r = tracker.update(unknown.data(), unknown.size(), 1, 14, true, locate);
  assert(r.objects == 2 && !r.moved);
  unknown[0].longitude = 29.8f;
  unknown[0].updated_epoch = 110;
  r = tracker.update(unknown.data(), unknown.size(), 2, 14, true, locate);
  assert(r.objects == 2 && !r.moved && !r.new_objects);
  const auto message = summary(r, "Kyiv Oblast", 2);
  assert(message.find("Watching: Kyiv Oblast") == 0);
  assert(summary(r, "Київська обл.", 0).find("Стежимо:") == 0);
  assert(summary(r, "Киевская обл.", 1).find("Слежение:") == 0);
  std::puts("REGION_WATCH_NATIVE=PASS reorder move enter exit missing selection stale languages");
}
