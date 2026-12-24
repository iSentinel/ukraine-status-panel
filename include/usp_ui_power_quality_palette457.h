#pragma once
/** Stable semantic colors used by the Power quality label. */

#include <cstdint>

namespace usp_ui_power_quality_palette457 {

enum class Quality : uint8_t {
  NOT_CONFIGURED,
  LIVE,
  CACHED_OR_STALE,
};

constexpr uint32_t color(Quality quality) {
  switch (quality) {
    case Quality::LIVE: return 0x4ADE80;
    case Quality::CACHED_OR_STALE: return 0xFACC15;
    case Quality::NOT_CONFIGURED: default: return 0x90A4B8;
  }
}

}  // namespace usp_ui_power_quality_palette457
