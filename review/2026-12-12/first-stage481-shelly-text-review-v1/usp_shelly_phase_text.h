#pragma once

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <string>

#include "usp_pro3em_phase_quality_451.h"

/** Shelly phase readings as text; a phase without data is shown as "--". */
namespace usp_shelly_phase_text {

/** Voltage with "!" when it needs attention, for example "198!". */
template<class Phase>
std::string volts(const Phase &phase) {
  if (!phase.valid || !std::isfinite(phase.voltage)) return "--";
  char text[16];
  std::snprintf(text, sizeof(text), "%.0f%s", phase.voltage,
                usp_pro3em_phase_quality_451::marker(
                    phase.valid, phase.meter_error, phase.warning,
                    phase.voltage));
  return text;
}

/** Frequency; a phase without voltage has none. */
template<class Phase>
std::string frequency(const Phase &phase) {
  if (!phase.valid || !std::isfinite(phase.freq)) return "-- Hz";
  char text[16];
  std::snprintf(text, sizeof(text), "%.2f Hz", phase.freq);
  return text;
}

/** Main line: voltage and power of the phase that feeds the home. */
template<class Phase>
std::string headline(size_t index, const Phase &phase) {
  if (index >= 3) return "-- V";
  const std::string name = "L" + std::to_string(index + 1);
  if (!phase.valid || !std::isfinite(phase.voltage)) return name + " -- V";
  if (!std::isfinite(phase.act_power)) {
    char voltage[32];
    std::snprintf(voltage, sizeof(voltage), " %.1f V · -- W%s",
                  phase.voltage, phase.warning ? " !" : "");
    return name + voltage;
  }
  char text[48];
  std::snprintf(text, sizeof(text), " %.1f V · %.0f W%s", phase.voltage,
                phase.act_power, phase.warning ? " !" : "");
  return name + text;
}

/** Second line: all voltages, or only the frequency for one used phase. */
template<class Phase>
std::string detail(const std::array<Phase, 3> &phases, size_t selected,
                   bool single_phase) {
  const std::string selected_frequency =
      selected < phases.size() ? frequency(phases[selected]) : "-- Hz";
  if (single_phase) return selected_frequency;
  return "L1 " + volts(phases[0]) + " · L2 " + volts(phases[1]) + " · L3 " +
         volts(phases[2]) + " V · " + selected_frequency;
}

}  // namespace usp_shelly_phase_text
