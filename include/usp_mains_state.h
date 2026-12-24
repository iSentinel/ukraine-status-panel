#pragma once
// Turns one Shelly reading into a plain answer: is there mains power?
// Used by the "actual" bar on the Power page and by SvitloBot, so both
// always agree.

#include <cmath>
#include <cstdint>

namespace usp_mains_state {

enum class State : uint8_t { UNKNOWN = 0, ON = 1, OFF = 2 };

// Between the two limits the reading proves nothing, so it stays UNKNOWN.
constexpr float ON_FROM_VOLTS = 100.0f;
constexpr float OFF_BELOW_VOLTS = 50.0f;

/**
 * Only a fresh and valid voltage counts. A silent meter is UNKNOWN, not
 * "no power": the meter may have lost Wi-Fi while the lights are on.
 */
inline State classify(bool fresh, bool valid, bool meter_error, float voltage) {
  if (!fresh || !valid || meter_error || !std::isfinite(voltage) || voltage < 0)
    return State::UNKNOWN;
  if (voltage >= ON_FROM_VOLTS) return State::ON;
  return voltage < OFF_BELOW_VOLTS ? State::OFF : State::UNKNOWN;
}

}  // namespace usp_mains_state
