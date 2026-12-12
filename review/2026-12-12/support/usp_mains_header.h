#pragma once

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>

namespace usp_mains_header {

// Match current Shelly Telegram status thresholds, not its alert dwell timer.
enum class Severity : uint8_t {
  Unavailable, Normal, Low, CriticalLow, High, CriticalHigh, MeterFault
};

inline Severity classify_voltage(float voltage) {
  if (voltage <= 190.0f) return Severity::CriticalLow;
  if (voltage >= 255.0f) return Severity::CriticalHigh;
  if (voltage <= 207.0f) return Severity::Low;
  if (voltage >= 253.0f) return Severity::High;
  return Severity::Normal;
}

struct Presentation {
  std::string text{"--"};
  uint32_t background{0x202B3AU};
  uint32_t foreground{0x90A4B8U};
  Severity severity{Severity::Unavailable};
};

inline Presentation present(bool enabled, bool configured, uint32_t sequence,
                            bool auth_required, bool reachable,
                            bool channel_valid, bool meter_error,
                            float voltage) {
  if (!enabled || !configured || sequence == 0U || auth_required ||
      !reachable || !channel_valid || !std::isfinite(voltage)) {
    return {};
  }

  char text[16];
  std::snprintf(text, sizeof(text), "%.0fV", static_cast<double>(voltage));
  Presentation result;
  result.text = text;
  result.severity = meter_error ? Severity::MeterFault :
      classify_voltage(voltage);
  if (result.severity == Severity::CriticalLow ||
      result.severity == Severity::CriticalHigh ||
      result.severity == Severity::MeterFault) {
    result.background = 0x3B1820U;
    result.foreground = 0xF87171U;
  } else if (result.severity == Severity::Low ||
             result.severity == Severity::High) {
    result.background = 0x493217U;
    result.foreground = 0xFCD34DU;
  } else {
    result.background = 0x123B2AU;
    result.foreground = 0x4ADE80U;
  }
  return result;
}

}  // namespace usp_mains_header
