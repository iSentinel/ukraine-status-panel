#pragma once
// Text of one phase row on the Power page, for example
// "L1 · 231 V · 1.25 A · 250 W · 50.0 Hz". Missing values show as "--".

#include <cmath>
#include <cstdio>
#include <string>

namespace usp_power_phases {

/** Write a number with its unit, or "--" when the meter did not give it. */
inline std::string value(bool valid, float number, int decimals,
                         const char *unit) {
  char text[24];
  if (!valid || !std::isfinite(number))
    std::snprintf(text, sizeof(text), "-- %s", unit);
  else
    std::snprintf(text, sizeof(text), "%.*f %s", decimals,
                  static_cast<double>(number), unit);
  return text;
}

/**
 * Phase is any type with the Shelly phase fields. The mark comes from the
 * existing phase quality rules: "!" is out of range, "?" is not measured.
 */
template<class Phase>
std::string row(int index, const Phase &phase, const char *mark) {
  std::string text = "L" + std::to_string(index + 1) + mark + " · ";
  text += value(phase.valid, phase.voltage, 0, "V") + " · ";
  text += value(phase.valid, phase.current, 2, "A") + " · ";
  text += value(phase.valid, phase.act_power, 0, "W") + " · ";
  return text + value(phase.valid, phase.freq, 1, "Hz");
}

}  // namespace usp_power_phases
