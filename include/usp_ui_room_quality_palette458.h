#pragma once
/** Shared semantic Room text colors, preserving the prior LCD RGB palette. */

#include <cstdint>

#include "usp_room_sensor_health.h"

namespace usp_ui_room_quality_palette458 {

constexpr uint32_t CACHED = 0xFACC15;
constexpr uint32_t TEMPERATURE = 0xF8FAFC;
constexpr uint32_t HUMIDITY = 0x38BDF8;
constexpr uint32_t LIVE = 0x4ADE80;
constexpr uint32_t MISSING = 0x91A8B2;

constexpr uint32_t temperature(bool cached) {
  return cached ? CACHED : TEMPERATURE;
}

constexpr uint32_t humidity(bool cached) {
  return cached ? CACHED : HUMIDITY;
}

constexpr uint32_t status(usp_room_sensor_health::State state) {
  using usp_room_sensor_health::State;
  return state == State::Live ? LIVE
      : (state == State::Missing ? MISSING : CACHED);
}

}  // namespace usp_ui_room_quality_palette458
