#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <vector>
#include "usp_map_cache_renderer_qr428.h"

// An isolated no-device C++ test of the full 27-color RGB565 contract.
int main() {
  constexpr size_t n = static_cast<size_t>(usp_map_cache_data::WIDTH)
                       * usp_map_cache_data::HEIGHT;
  std::vector<uint16_t> frame(n, 0xDEAD);
  usp_map_cache::Renderer renderer(frame.data());
  uint16_t colors[27]{};
  for (size_t i = 0; i < 27U; ++i) {
    colors[i] = static_cast<uint16_t>(0x0100 + i * 7);
  }

  if (renderer.ready() || renderer.same_colors(colors)) return 1;
  if (!renderer.cold_begin(colors)) return 2;
  if (renderer.same_colors(colors)) return 3;
  for (unsigned step = 0; !renderer.ready() && step < 100; ++step) {
    renderer.cold_step(300000);
  }
  if (!renderer.ready() || !renderer.same_colors(colors)) return 4;
  auto baseline = frame;
  if (renderer.update(colors) || frame != baseline) return 5;

  for (size_t index = 0; index < 27U; ++index) {
    const auto old = colors[index];
    colors[index] ^= 0x0001;
    if (renderer.same_colors(colors)) return 6;
    if (!renderer.update(colors)) return 7;
    if (!renderer.same_colors(colors)) return 8;
    auto unchanged = frame;
    if (renderer.update(colors) || frame != unchanged) return 9;
    colors[index] = old;
    if (renderer.same_colors(colors) || !renderer.update(colors)) return 10;
    if (!renderer.same_colors(colors)) return 11;
  }
  if (frame != baseline) return 12;
  std::cout << "QR428_FULLSCREEN_COLOR_GUARD_NATIVE=PASS"
            << " cold=YES unchanged_no_write=YES all27_changes=YES\n";
  return 0;
}
