#pragma once

#include <cstdint>
#include <string>

#include "usp_ui_i18n_0_115_107.h"

namespace usp_weather_quality461 {

struct Presentation {
  std::string text;
  uint32_t color;
};

/** Use one set of flags for both the status text and its color. */
inline Presentation presentation(bool valid, bool stale, bool fetch_ok,
                                 uint8_t lang) {
  return {
      usp_ui_i18n::compact_weather_status(valid, stale, fetch_ok, lang),
      valid && !stale && fetch_ok ? 0x4ADE80U : 0xFACC15U,
  };
}

}  // namespace usp_weather_quality461
