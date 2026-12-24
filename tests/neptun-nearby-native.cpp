// Desktop test for the "nearest threat" list (components/usp_neptun).
// Checks the distance and direction math, the approach rule and that the
// nearest threat is kept even when the map list keeps only the newest ones.
#include "neptun_nearby.h"
#include "neptun_threat_parser.h"

#include <cassert>
#include <cmath>
#include <cstdio>
#include <sstream>
#include <string>

using namespace esphome::usp_neptun;

namespace {

// Kyiv city centre, used as the home point in every case below.
constexpr HomePoint kKyiv{50.4501f, 30.5234f, true};

bool near(float value, float expected, float tolerance) {
  return std::fabs(value - expected) <= tolerance;
}

ThreatPoint point_at(float latitude, float longitude, int16_t heading) {
  ThreatPoint point;
  point.latitude = latitude;
  point.longitude = longitude;
  point.heading_deg = heading;
  point.updated_epoch = 1000;
  point.kind = ThreatPointKind::UAV;
  return point;
}

void math() {
  using namespace nearby_math;
  // Kyiv to Lviv is about 469 km to the west.
  assert(near(distance_km(50.4501f, 30.5234f, 49.8397f, 24.0297f), 469.0f, 5.0f));
  const float west = bearing_deg(50.4501f, 30.5234f, 49.8397f, 24.0297f);
  assert(west > 255.0f && west < 270.0f);
  assert(near(distance_km(50.0f, 30.0f, 50.0f, 30.0f), 0.0f, 0.001f));
  assert(near(normalize_deg(-90.0f), 270.0f, 0.001f));
  assert(near(angle_between(350.0f, 10.0f), 20.0f, 0.001f));
}

void approach() {
  // A drone 30 km north of Kyiv flying south (180) comes towards home.
  const auto towards = describe_nearby(point_at(50.72f, 30.52f, 180), kKyiv);
  assert(towards.approach == Approach::TOWARDS);
  assert(towards.bearing_deg <= 1 || towards.bearing_deg >= 359);
  assert(near(towards.distance_km, 30.0f, 1.0f));
  // The same drone flying north goes away; no course means unknown.
  assert(describe_nearby(point_at(50.72f, 30.52f, 0), kKyiv).approach ==
         Approach::AWAY);
  assert(describe_nearby(point_at(50.72f, 30.52f, -1), kKyiv).approach ==
         Approach::UNKNOWN);
}

void list_rules() {
  NearbyList list;
  list.offer(point_at(50.6f, 30.5f, -1));  // No home yet: ignored.
  assert(list.count() == 0);
  list.reset(kKyiv);
  list.offer(point_at(46.48f, 30.73f, -1));  // Odesa, too far (> 300 km).
  list.offer(point_at(51.00f, 30.52f, -1));  // About 61 km.
  list.offer(point_at(50.55f, 30.52f, -1));  // About 11 km.
  list.offer(point_at(50.80f, 30.52f, -1));  // About 39 km.
  list.offer(point_at(51.20f, 30.52f, -1));  // About 83 km: fourth, dropped.
  assert(list.count() == NEARBY_CAPACITY);
  assert(near(list.items()[0].distance_km, 11.0f, 1.0f));
  assert(near(list.items()[1].distance_km, 39.0f, 1.0f));
  assert(near(list.items()[2].distance_km, 61.0f, 1.0f));
  list.keep_fresh(1000 + THREAT_POINT_TTL_SECONDS + 1);  // All too old.
  assert(list.count() == 0);
}

// Thirty-six drones: the newest ones are far away, the oldest one is close.
std::string many_threats_json() {
  std::ostringstream out;
  out << R"({"threats":[)";
  for (int index = 0; index < 36; ++index) {
    if (index) out << ',';
    const int second = 59 - index;  // Later entries are older.
    const char *lat = index == 35 ? "50.50" : "49.00";
    out << "{\"id\":\"p" << index << "\",\"region\":\"Київ\",\"type\":\"uav\","
        << "\"status\":\"active\",\"lat\":" << lat << ",\"lon\":30.52,"
        << "\"positionQuality\":\"confirmed\",\"updatedAt\":\"2026-10-20T20:22:"
        << (second < 10 ? "0" : "") << second << "Z\"}";
  }
  out << R"(],"serverTime":"2026-10-20T20:23:48Z"})";
  return out.str();
}

void parser_keeps_nearest() {
  const std::string text = many_threats_json();
  for (size_t chunk : {1U, 13U, 4096U}) {
    ThreatScanner scanner;
    scanner.set_home(kKyiv);
    for (size_t index = 0; index < text.size(); index += chunk)
      scanner.feed(text.data() + index, std::min(chunk, text.size() - index));
    const auto &result = scanner.result();
    assert(scanner.complete());
    assert(result.point_dropped_capacity == 4);  // The map lost 4 points.
    assert(result.nearby_count == NEARBY_CAPACITY);
    assert(near(result.nearby[0].distance_km, 5.5f, 1.0f));  // Still here.
  }
  ThreatScanner no_home;  // Without a home point the list stays empty.
  no_home.feed(text.data(), text.size());
  assert(no_home.result().nearby_count == 0);
}

}  // namespace

int main() {
  math();
  approach();
  list_rules();
  parser_keeps_nearest();
  std::puts("NEPTUN_NEARBY=PASS math approach list parser");
  return 0;
}
