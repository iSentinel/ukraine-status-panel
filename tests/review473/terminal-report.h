#pragma once
// Fixed bounded terminal report. Format only outside the measurement window.
#include "terminal-observation.h"
#include <cstddef>
#include <cstdio>

namespace usp_memory_terminal {
constexpr size_t kReportBytes = 128;

inline bool valid_terminal(const Report &r) {
  const auto code = static_cast<uint32_t>(r.end);
  if (code == 0 || code > static_cast<uint32_t>(End::Protocol) || r.pending ||
      r.polls > 180 || r.busy > 180 || r.cooldown > 180 ||
      r.attempts > 8 || r.successes > 8 || r.failures > 1)
    return false;
  if (r.polls != r.busy + r.cooldown + r.attempts ||
      r.attempts != r.successes + r.failures)
    return false;
  if (r.end == End::Complete)
    return r.attempts == 8 && r.successes == 8;
  if (r.end == End::Deadline)
    return r.attempts < 8 && r.failures == 0;
  return true;
}

inline bool format_terminal(const Report &r, char *out, size_t capacity) {
  if (!out || capacity == 0) return false;
  out[0] = '\0';
  if (!valid_terminal(r)) return false;
  const int n = std::snprintf(out, capacity,
      "v=1 end=%lu polls=%lu busy=%lu cooldown=%lu attempts=%lu ok=%lu fail=%lu",
      static_cast<unsigned long>(r.end), static_cast<unsigned long>(r.polls),
      static_cast<unsigned long>(r.busy), static_cast<unsigned long>(r.cooldown),
      static_cast<unsigned long>(r.attempts), static_cast<unsigned long>(r.successes),
      static_cast<unsigned long>(r.failures));
  if (n < 0 || static_cast<size_t>(n) >= capacity) {
    out[0] = '\0';
    return false;
  }
  return true;
}
}  // namespace usp_memory_terminal
