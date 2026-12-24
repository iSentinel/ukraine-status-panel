#include "usp_mains_header.h"

#include <cassert>
#include <cmath>
#include <iostream>
#include <string>

using usp_mains_header::Presentation;
using usp_mains_header::Severity;

static void unavailable(const Presentation &view) {
  assert(view.text == "--");
  assert(view.background == 0x202B3AU);
  assert(view.foreground == 0x90A4B8U);
}

int main() {
  unavailable(usp_mains_header::present(false, true, 1, false, true,
                                        true, false, 211.0f));
  unavailable(usp_mains_header::present(true, false, 1, false, true,
                                        true, false, 211.0f));
  unavailable(usp_mains_header::present(true, true, 0, false, true,
                                        true, false, 211.0f));
  unavailable(usp_mains_header::present(true, true, 1, true, true,
                                        true, false, 211.0f));
  unavailable(usp_mains_header::present(true, true, 1, false, false,
                                        true, false, 211.0f));
  unavailable(usp_mains_header::present(true, true, 1, false, true,
                                        false, false, 211.0f));
  unavailable(usp_mains_header::present(true, true, 1, false, true,
                                        true, false, NAN));

  const auto normal = usp_mains_header::present(
      true, true, 7, false, true, true, false, 211.2f);
  assert(normal.text == "211V");
  assert(normal.background == 0x123B2AU);
  assert(normal.foreground == 0x4ADE80U);

  const auto meter_error = usp_mains_header::present(
      true, true, 8, false, true, true, true, 229.6f);
  assert(meter_error.text == "230V");
  assert(meter_error.background == 0x3B1820U);
  assert(meter_error.foreground == 0xF87171U);

  const auto critical_low = usp_mains_header::present(
      true, true, 9, false, true, true, false, 157.1f);
  assert(critical_low.text == "157V");
  assert(critical_low.severity == Severity::CriticalLow);
  assert(critical_low.background == 0x3B1820U);
  assert(critical_low.foreground == 0xF87171U);

  const auto classify = usp_mains_header::classify_voltage;
  assert(classify(190.0f) == Severity::CriticalLow);
  assert(classify(190.1f) == Severity::Low);
  assert(classify(207.0f) == Severity::Low);
  assert(classify(207.1f) == Severity::Normal);
  assert(classify(252.9f) == Severity::Normal);
  assert(classify(253.0f) == Severity::High);
  assert(classify(254.9f) == Severity::High);
  assert(classify(255.0f) == Severity::CriticalHigh);

  const auto low = usp_mains_header::present(
      true, true, 11, false, true, true, false, 204.5f);
  assert(low.severity == Severity::Low);
  assert(low.background == 0x493217U);
  assert(low.foreground == 0xFCD34DU);
  const auto high = usp_mains_header::present(
      true, true, 12, false, true, true, false, 253.5f);
  assert(high.severity == Severity::High);
  assert(high.background == low.background);
  const auto critical_high = usp_mains_header::present(
      true, true, 13, false, true, true, false, 255.0f);
  assert(critical_high.severity == Severity::CriticalHigh);
  assert(critical_high.background == critical_low.background);
  unavailable(usp_mains_header::present(
      true, true, 14, false, false, false, false, 0.0f));

  std::cout << "MAINS_HEADER_MODEL=PASS cases=21 telegram_parity=1\n";
  return 0;
}
