#pragma once
// Nearest threats relative to the panel's home point.
//
// The formulas follow the MIT-licensed Air Threat Monitor project
// (https://github.com/serg-ill/air-threat-monitor, calculations.py):
// great-circle distance, initial bearing and a 45 degree "approach cone".
// Everything here is plain math without ESPHome or LVGL, so it can be
// tested on a desktop computer (tests/neptun-nearby-native.cpp).

#include "neptun_threat_point.h"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace esphome::usp_neptun {

// How many nearest threats the panel keeps. Three rows fit in the
// quick settings shade and in the home screen line.
static constexpr size_t NEARBY_CAPACITY = 3;

// Distance thresholds used for colours, in kilometres.
static constexpr float NEARBY_CRITICAL_KM = 20.0f;
static constexpr float NEARBY_WARNING_KM = 50.0f;
// Threats further away than this are ignored by the "nearby" list.
static constexpr float NEARBY_MAX_KM = 300.0f;
// A threat "approaches" when its course points at home within this angle.
static constexpr float NEARBY_APPROACH_CONE_DEG = 45.0f;

// The place the panel measures distances from (the weather city).
struct HomePoint {
  float latitude{0.0f};
  float longitude{0.0f};
  bool valid{false};
};

// Whether a threat is moving towards home.
enum class Approach : uint8_t {
  UNKNOWN = 0,  // The source gave no course for this threat.
  AWAY = 1,
  TOWARDS = 2,
};

// One threat with its position relative to home.
struct NearbyThreat {
  ThreatPoint point{};
  float distance_km{0.0f};
  uint16_t bearing_deg{0};  // Direction from home to the threat, 0 = north.
  Approach approach{Approach::UNKNOWN};
};

namespace nearby_math {

static constexpr float EARTH_RADIUS_KM = 6371.0088f;
static constexpr float DEG_TO_RAD = 0.017453292519943295f;
static constexpr float RAD_TO_DEG = 57.29577951308232f;

// Bring any angle into the range [0, 360).
inline float normalize_deg(float degrees) {
  float value = std::fmod(degrees, 360.0f);
  return value < 0.0f ? value + 360.0f : value;
}

// Smallest difference between two directions, from 0 to 180 degrees.
inline float angle_between(float first, float second) {
  return std::fabs(normalize_deg(first - second + 180.0f) - 180.0f);
}

// Great-circle distance in kilometres (haversine formula).
inline float distance_km(float lat1, float lon1, float lat2, float lon2) {
  const float phi1 = lat1 * DEG_TO_RAD;
  const float phi2 = lat2 * DEG_TO_RAD;
  const float d_phi = (lat2 - lat1) * DEG_TO_RAD;
  const float d_lambda = (lon2 - lon1) * DEG_TO_RAD;
  const float s_phi = std::sin(d_phi / 2.0f);
  const float s_lambda = std::sin(d_lambda / 2.0f);
  float h = s_phi * s_phi + std::cos(phi1) * std::cos(phi2) * s_lambda * s_lambda;
  h = std::fmin(1.0f, std::fmax(0.0f, h));
  return EARTH_RADIUS_KM * 2.0f * std::atan2(std::sqrt(h), std::sqrt(1.0f - h));
}

// Initial compass direction from the first point to the second one.
inline float bearing_deg(float lat1, float lon1, float lat2, float lon2) {
  const float phi1 = lat1 * DEG_TO_RAD;
  const float phi2 = lat2 * DEG_TO_RAD;
  const float d_lambda = (lon2 - lon1) * DEG_TO_RAD;
  const float y = std::sin(d_lambda) * std::cos(phi2);
  const float x = std::cos(phi1) * std::sin(phi2) -
                  std::sin(phi1) * std::cos(phi2) * std::cos(d_lambda);
  return normalize_deg(std::atan2(y, x) * RAD_TO_DEG);
}

}  // namespace nearby_math

// Describe one threat relative to home.
inline NearbyThreat describe_nearby(const ThreatPoint &point,
                                    const HomePoint &home) {
  using namespace nearby_math;
  NearbyThreat item;
  item.point = point;
  item.distance_km = distance_km(home.latitude, home.longitude,
                                 point.latitude, point.longitude);
  item.bearing_deg = static_cast<uint16_t>(
      std::lround(bearing_deg(home.latitude, home.longitude,
                              point.latitude, point.longitude)) % 360);
  if (point.heading_deg >= 0) {
    // Direction the threat must fly to reach home.
    const float to_home = bearing_deg(point.latitude, point.longitude,
                                      home.latitude, home.longitude);
    const bool towards = angle_between(point.heading_deg, to_home) <=
                         NEARBY_APPROACH_CONE_DEG;
    item.approach = towards ? Approach::TOWARDS : Approach::AWAY;
  }
  return item;
}

// A short list of the closest threats, sorted from nearest to furthest.
// It is filled while the threat list is read, so the nearest threat is
// never lost, even when the map keeps only the newest points.
class NearbyList {
 public:
  void reset(const HomePoint &home) {
    home_ = home;
    count_ = 0;
  }

  // Consider one threat. Far threats and an unknown home are skipped.
  void offer(const ThreatPoint &point) {
    if (!home_.valid) return;
    const NearbyThreat item = describe_nearby(point, home_);
    if (!(item.distance_km <= NEARBY_MAX_KM)) return;
    size_t position = 0;
    while (position < count_ && items_[position].distance_km <= item.distance_km)
      ++position;
    if (position >= NEARBY_CAPACITY) return;
    const size_t last = count_ < NEARBY_CAPACITY ? count_ : NEARBY_CAPACITY - 1;
    for (size_t index = last; index > position; --index)
      items_[index] = items_[index - 1];
    items_[position] = item;
    if (count_ < NEARBY_CAPACITY) ++count_;
  }

  // Drop entries that became too old compared with the server time.
  void keep_fresh(uint32_t server_epoch) {
    size_t output = 0;
    for (size_t index = 0; index < count_; ++index) {
      if (!threat_point_fresh(server_epoch, items_[index].point.updated_epoch))
        continue;
      items_[output++] = items_[index];
    }
    count_ = output;
  }

  size_t count() const { return count_; }
  const std::array<NearbyThreat, NEARBY_CAPACITY> &items() const {
    return items_;
  }

 private:
  HomePoint home_{};
  std::array<NearbyThreat, NEARBY_CAPACITY> items_{};
  size_t count_{0};
};

}  // namespace esphome::usp_neptun
