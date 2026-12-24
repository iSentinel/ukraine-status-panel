#pragma once

#include <cstdint>

namespace usp_ui_design_tokens {

constexpr uint32_t BACKGROUND = 0x07111F;
constexpr uint32_t NONE = 0x34424E;
constexpr uint32_t LIVE = 0x1F8A4C;
constexpr uint32_t UAV = 0xF5BE26;
constexpr uint32_t MISSILE = 0xDC3545;
constexpr uint32_t BALLISTIC = 0xA855F7;
constexpr uint32_t AIRCRAFT = 0xF97316;
constexpr uint32_t WATCHED = 0x67E8F9;
constexpr uint32_t WATCH_BORDER = 0x22D3EE;
constexpr uint8_t MARKER_RADIUS = 12;
constexpr uint8_t MARKER_WIDTH = 28;
constexpr uint8_t MARKER_HEIGHT = 24;
constexpr uint8_t CARD_RADIUS = 8;

enum class DataState : uint8_t {
  NO_DATA, LIVE, CACHED, STALE, ERROR,
};

/** State semantics are separate from device connection or alert severity. */
constexpr uint32_t state_color(DataState state) {
  switch (state) {
    case DataState::LIVE: return LIVE;
    case DataState::CACHED: return UAV;
    case DataState::STALE: return AIRCRAFT;
    case DataState::ERROR: return MISSILE;
    case DataState::NO_DATA: default: return NONE;
  }
}
}  // namespace usp_ui_design_tokens
