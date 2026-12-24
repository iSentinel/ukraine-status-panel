#include "usp_fullscreen_region_watch_452.h"

#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <utility>

using usp_fullscreen_region_watch::Tracker;
using esphome::usp_neptun::ThreatPoint;

ThreatPoint sample(uint32_t id, float longitude, uint32_t epoch) {
  ThreatPoint point{};
  point.id_hash = id;
  point.longitude = longitude;
  point.latitude = 50.0f;
  point.updated_epoch = epoch;
  return point;
}

int main() {
  const auto region_of = [](const ThreatPoint &point) -> uint16_t {
    return point.longitude < 30.0f ? 14U : 9U;
  };
  uint32_t cases = 0;
  for (uint16_t selected = 1; selected <= 25; ++selected) {
    Tracker watch;
    std::array<ThreatPoint, 8> points{};
    for (size_t index = 0; index < points.size(); ++index) {
      points[index] = sample(static_cast<uint32_t>(index + 100),
                             index % 2 == 0 ? 29.2f : 31.2f, 100);
    }
    auto report = watch.update(
        points.data(), points.size(), 1, selected, true, region_of);
    const int expected = selected == 14 || selected == 9 ? 4 : 0;
    assert(report.objects == expected);
    for (unsigned rotate = 0; rotate < 256; ++rotate) {
      // The same accepted positions in a different order are not motion.
      const size_t index = rotate % points.size();
      std::swap(points[index], points[(index + 1) % points.size()]);
      report = watch.update(
          points.data(), points.size(), rotate + 2, selected, true, region_of);
      assert(report.objects == expected);
      assert(report.moved == 0 && report.entered == 0);
      assert(report.new_objects == 0 && report.left == 0);
      assert(report.missing == 0);
      ++cases;
    }
    report = watch.update(points.data(), points.size(), 400, selected,
                          false, region_of);
    assert(!report.available && report.objects == 0);
    points[0] = sample(999, 29.6f, 200);
    report = watch.update(points.data(), points.size(), 401, selected,
                          true, region_of);
    assert(report.new_objects == 0 && report.missing == 0);
    assert(report.moved == 0 && report.left == 0);
    ++cases;
  }
  std::printf("R43318_WATCH452_MATRIX=PASS cases=%u selected_regions=25 "
              "reordering_and_stale=1 fabricated_transitions=0\n", cases);
}
