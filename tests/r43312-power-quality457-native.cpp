#include "usp_power_atomic_text457.h"
#include <cassert>
#include <cstdint>
#include <cstdio>

struct View {
  struct Timeline { bool valid{false}; } timeline{};
  bool configured{false};
  bool stale{false};
  bool fetch_ok{false};
};

int main() {
  using usp_ui_power_quality_palette457::Quality;
  using usp_ui_power_quality_palette457::color;
  static_assert(color(Quality::NOT_CONFIGURED) == 0x90A4B8);
  static_assert(color(Quality::LIVE) == 0x4ADE80);
  static_assert(color(Quality::CACHED_OR_STALE) == 0xFACC15);
  int cases = 0;
  for (bool configured : {false, true}) {
    for (bool valid : {false, true}) {
      for (bool stale : {false, true}) {
        for (bool fetch : {false, true}) {
          View view{};
          view.configured = configured;
          view.timeline.valid = valid;
          view.stale = stale;
          view.fetch_ok = fetch;
          const uint32_t expected = !configured ? 0x90A4B8
              : (valid && !stale && fetch ? 0x4ADE80 : 0xFACC15);
          assert(usp_power_atomic_text457::provider_color(view) == expected);
          ++cases;
        }
      }
    }
  }
  assert(cases == 16);
  std::puts("R43312_POWER_QUALITY457_NATIVE=PASS combinations16 rgb_unchanged");
}
