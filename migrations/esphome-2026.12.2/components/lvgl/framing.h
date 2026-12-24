#pragma once
#include <cstdint>

namespace usp_lvgl_bound477 {
// Correlation label only, never a credential or an attestation.
struct Framing {
  static constexpr uint32_t limit=32;
  uint32_t high{},low{},sequence{};
  bool started{},stopped{};
  bool begin(uint32_t a,uint32_t b) {
    if(started || stopped) return false;
    if(!a && !b) { stopped=true; return false; }
    high=a; low=b; started=true; return true;
  }
  bool active() const { return started && !stopped; }
  void advance() {
    if(active() && ++sequence>=limit) stopped=true;
  }
};
}
