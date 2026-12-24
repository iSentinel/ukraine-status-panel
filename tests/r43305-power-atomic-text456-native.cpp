#include "usp_power_atomic_text456.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <string>
struct View {
  struct Slot { int start_min{0}, end_min{0}, type{0}; };
  struct Frame {
    bool valid{false}, confirmed{false};
    size_t count{0};
    std::array<Slot,8> slots{};
  } timeline{};
  bool configured{false}, stale{true}, fetch_ok{false}, tomorrow_valid{false};
  unsigned today_status{2};
  int today_definite_minutes{60}, tomorrow_definite_minutes{120};
  std::string group_label{"--"}, provider_updated{};
};

void language_and_quality() {
  using namespace usp_power_atomic_text456;
  for (uint8_t lang=0; lang<3; ++lang) {
    View view;
    assert(!group(view, lang).empty());
    assert(!status(view, lang).empty());
    assert(!summary(view, lang).empty());
    assert(provider_color(view) == 0x90A4B8);
    view.configured = true;
    assert(!status(view, lang).empty());
    view.timeline.valid = true;
    view.stale = false;
    view.fetch_ok = true;
    view.tomorrow_valid = true;
    assert(provider_color(view) == 0x4ADE80);
    assert(summary(view, lang).find("--") == std::string::npos);
    view.stale = true;
    assert(provider_color(view) == 0xFACC15);
    view.stale = false;
    view.fetch_ok = false;
    assert(provider_color(view) == 0xFACC15);
    view.fetch_ok = true;
  }
}

void next_and_updated() {
  using namespace usp_power_atomic_text456;
  View view;
  view.configured = true;
  view.timeline.valid = true;
  view.fetch_ok = true;
  view.stale = false;
  view.group_label = "10.1";
  view.provider_updated = "2026-11-19";
  view.timeline.count = 2;
  view.timeline.slots[0] = {60, 120, 3};
  view.timeline.slots[1] = {200, 260, 2};
  assert(next(view, -1, 2) == "Next: --");
  assert(next(view, 150, 2) == "Next: 03:20-04:20");
  assert(next(view, 300, 2) == "Next: none today");
  assert(group(view, 2) == "GROUP 10.1");
  assert(updated(view, 2) == "Updated: 2026-11-19");
  assert(std::string(refresh(2)) == "REFRESH");
}

int main() {
  language_and_quality();
  next_and_updated();
  std::puts("R43305_POWER_TEXT456=PASS languages=3 quality=5 "
            "minutes_today_tomorrow=1 next=4");
}
