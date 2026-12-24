#pragma once

#include <array>
#include <cmath>
#include <cstdint>

namespace esphome::usp_region_temperature {

struct ReferencePoint {
  uint16_t region_id;
  double latitude;
  double longitude;
};

inline constexpr uint32_t MAX_SAMPLE_AGE_SECONDS = 5400;
inline constexpr uint32_t MAX_FUTURE_SKEW_SECONDS = 300;
inline constexpr std::array<ReferencePoint, 26> REFERENCE_POINTS{{
    {4, 48.705822, 28.627576}, {8, 51.329136, 24.719312},
    {16, 49.218555, 38.987995}, {9, 48.328461, 35.155147},
    {28, 47.759113, 37.711537}, {10, 50.616974, 28.342167},
    {11, 48.342693, 23.321881}, {12, 47.427040, 35.716516},
    {13, 48.617355, 24.673522}, {14, 50.331879, 30.865796},
    {15, 48.315353, 31.636982}, {9999, 45.305623, 34.237274},
    {27, 49.924168, 24.229078}, {17, 47.613583, 31.893223},
    {18, 47.093960, 30.398029}, {19, 49.646423, 34.058676},
    {5, 51.449654, 26.571488}, {20, 50.670647, 34.291207},
    {21, 49.387665, 25.517417}, {22, 49.955643, 36.413764},
    {23, 46.441386, 33.528167}, {3, 49.252403, 27.053101},
    {24, 49.127605, 31.249045}, {25, 51.609222, 31.842769},
    {26, 48.437057, 26.528070}, {31, 50.450000, 30.520000},
}};

inline const ReferencePoint *reference_point(uint16_t region_id) {
  for (const auto &point : REFERENCE_POINTS) {
    if (point.region_id == region_id) return &point;
  }
  return nullptr;
}

inline bool sample_fresh(uint32_t sample_epoch, uint32_t now_epoch) {
  const uint64_t sample = sample_epoch;
  const uint64_t now = now_epoch;
  if (sample > now + MAX_FUTURE_SKEW_SECONDS) return false;
  return sample + MAX_SAMPLE_AGE_SECONDS >= now;
}

inline bool temperature_valid(float value) {
  return std::isfinite(value) && value >= -80.0F && value <= 70.0F;
}

}  // namespace esphome::usp_region_temperature
