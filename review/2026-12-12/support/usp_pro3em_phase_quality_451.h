#pragma once

#include <cmath>

#include "usp_mains_header.h"

namespace usp_pro3em_phase_quality_451 {

/** Classify the voltage of a single valid phase, not the selected Home phase. */
inline bool outside_normal_voltage(bool valid, float voltage) {
  return valid && std::isfinite(voltage) &&
         usp_mains_header::classify_voltage(voltage) !=
             usp_mains_header::Severity::Normal;
}

/** Avoid silently marking an abnormal unselected phase as normal. */
inline bool needs_attention(bool valid, bool error, bool warning,
                            float voltage) {
  return valid && std::isfinite(voltage) &&
         (error || warning || outside_normal_voltage(valid, voltage));
}

/** Keep unreadable phase values visibly separate from legitimate zeroes. */
inline const char *marker(bool valid, bool error, bool warning, float voltage) {
  if (!valid || !std::isfinite(voltage)) return "?";
  return needs_attention(valid, error, warning, voltage) ? "!" : "";
}

}  // namespace usp_pro3em_phase_quality_451
