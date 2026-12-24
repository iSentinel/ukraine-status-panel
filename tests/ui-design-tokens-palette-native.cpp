#include "usp_ui_design_tokens.h"
#include "usp_alert_palette_0_115_114.h"

#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>

using namespace usp_ui_design_tokens;

struct PaletteCase {
  uint32_t source, accessible, mono;
};

static constexpr std::array<PaletteCase, 6> CASES{{
    {NONE, 0x56616D, 0x4D4D4D},
    {LIVE, 0x0072B2, 0xA6A6A6},
    {UAV, 0xF0E442, 0xD9D9D9},
    {MISSILE, 0xD55E00, 0xF2F2F2},
    {BALLISTIC, 0xCC79A7, 0xE0E0E0},
    {AIRCRAFT, 0xE69F00, 0xBFBFBF},
}};

int main() {
  for (const auto &item : CASES) {
    assert(usp_alert_palette::color_hex(item.source, 0) == item.source);
    assert(usp_alert_palette::color_hex(item.source, 1) == item.accessible);
    assert(usp_alert_palette::color_hex(item.source, 2) == item.mono);
  }
  assert(MARKER_WIDTH == 28 && MARKER_HEIGHT == 24);
  assert(state_color(DataState::CACHED) == UAV);
  assert(state_color(DataState::STALE) == AIRCRAFT);
  assert(state_color(DataState::ERROR) == MISSILE);
  std::puts("R43312_PALETTE_CONTRACT_NATIVE=PASS kinds=6 modes=3 "
            "geometry_unchanged=1");
}
