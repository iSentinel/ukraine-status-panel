#include "usp_fullscreen_region_watch_452.h"

#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <string>

using usp_fullscreen_region_watch::Tracker;
using esphome::usp_neptun::ThreatPoint;

ThreatPoint sample(uint32_t id, float lon, uint32_t epoch) {
  ThreatPoint point{};
  point.id_hash = id;
  point.longitude = lon;
  point.latitude = 50.0f;
  point.updated_epoch = epoch;
  return point;
}

uint16_t locate(const ThreatPoint &point) {
  return point.longitude < 30.0f ? 14U : 9U;
}

void test_stale_and_rollback() {
  Tracker watch;
  auto old = sample(111, 29.2f, 100);
  auto result = watch.update(&old, 1, 10, 14, true, locate);
  assert(result.available && result.objects == 1);
  result = watch.update(&old, 1, 10, 14, false, locate);
  assert(!result.available && result.objects == 0);
  auto incoming = sample(222, 29.3f, 200);
  result = watch.update(&incoming, 1, 11, 14, true, locate);
  assert(result.objects == 1 && !result.new_objects && !result.missing);
  incoming.longitude = 29.8f;
  incoming.updated_epoch = 300;
  result = watch.update(&incoming, 1, 2, 14, true, locate);
  assert(result.objects == 1 && !result.moved && !result.missing);
  result = watch.update(&incoming, 1, 0, 14, true, locate);
  assert(!result.available && !result.objects && !result.moved);
}

void test_duplicate_id() {
  Tracker watch;
  auto old = sample(111, 29.2f, 100);
  watch.update(&old, 1, 1, 14, true, locate);
  std::array<ThreatPoint, 2> duplicates{{
      sample(111, 29.7f, 200), sample(111, 29.8f, 200)}};
  auto result = watch.update(duplicates.data(), 2, 2, 14, true, locate);
  assert(result.objects == 2 && !result.moved && !result.new_objects);
  auto next = sample(111, 29.9f, 220);
  result = watch.update(&next, 1, 3, 14, true, locate);
  assert(result.objects == 1 && !result.moved && !result.missing);
  result = watch.update(nullptr, 0, 4, 14, true, locate);
  assert(!result.available && !result.missing);
}

void test_confirmed_movement() {
  Tracker watch;
  auto old = sample(111, 29.2f, 100);
  watch.update(&old, 1, 1, 14, true, locate);
  auto moved = sample(111, 29.8f, 120);
  auto report = watch.update(&moved, 1, 2, 14, true, locate);
  assert(report.objects == 1 && report.moved == 1);
  std::array<ThreatPoint, 1> none{};
  report = watch.update(none.data(), 0, 3, 14, true, locate);
  assert(report.objects == 0 && report.missing == 1);
  watch.reset();
  auto unknown = sample(0, 29.1f, 100);
  report = watch.update(&unknown, 1, 1, 14, true, locate);
  unknown.longitude = 29.8f;
  unknown.updated_epoch = 150;
  report = watch.update(&unknown, 1, 2, 14, true, locate);
  assert(report.objects == 1 && !report.moved && !report.new_objects);
}

int main() {
  test_stale_and_rollback();
  test_duplicate_id();
  test_confirmed_movement();
  Tracker watch;
  auto report = watch.update(nullptr, 0, 0, 14, false, locate);
  assert(usp_fullscreen_region_watch::summary(
      report, "Київ", 0).find("Стежимо:") == 0);
  assert(usp_fullscreen_region_watch::summary(
      report, "Киев", 1).find("Слежение:") == 0);
  assert(usp_fullscreen_region_watch::summary(
      report, "Kyiv", 2).find("Watching:") == 0);
  std::puts("R43318_WATCH452_NATIVE=PASS stale_reset=1 "
            "rollback=1 duplicate_id=1 movement=1 unknown_id=1 languages=3");
}
