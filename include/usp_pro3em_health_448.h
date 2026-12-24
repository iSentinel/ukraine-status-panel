#pragma once

#include <cstdint>
#include <string>

namespace usp_pro3em_health_448 {

/** Coherent display-facing health state from one completed RPC snapshot. */
struct Status {
  bool enabled{false};
  bool configured{false};
  bool auth_required{false};
  bool reachable{false};
  bool complete{false};
  uint32_t sequence{0};
  uint8_t meter_error_mask{0};
  uint8_t warning_mask{0};
};

/** Represent only the three physical Pro 3EM 3CT63 phase channels. */
inline std::string phase_names(uint8_t mask) {
  std::string result;
  for (uint8_t index = 0; index < 3; ++index) {
    if ((mask & (1U << index)) == 0) continue;
    if (!result.empty()) result += " ";
    result += "L" + std::to_string(index + 1);
  }
  return result;
}

/** Never claim CONNECTED when a phase contains a reported warning. */
inline std::string web_status(const Status &state) {
  if (!state.enabled) return "DISABLED";
  if (!state.configured) return "NOT CONFIGURED";
  if (state.sequence == 0) return "WAITING";
  if (state.auth_required) return "AUTH REQUIRED";
  if (!state.reachable) return "OFFLINE";
  if (!state.complete) return "PARTIAL / ERROR";
  if (((state.meter_error_mask | state.warning_mask) & ~0x07U) != 0)
    return "PARTIAL / ERROR";
  if (state.meter_error_mask != 0)
    return "METER ERROR " + phase_names(state.meter_error_mask);
  if (state.warning_mask != 0)
    return "PHASE WARNING " + phase_names(state.warning_mask);
  return "CONNECTED";
}

}  // namespace usp_pro3em_health_448
