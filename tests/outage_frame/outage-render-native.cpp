#include "usp_outage_segments.h"
#include <array>
#include <cassert>
#include <cstdio>
struct Frame {
  struct Slot {
    uint16_t start_min{0};
    uint16_t end_min{0};
    uint8_t type{0};
  };
  bool valid{true};
  size_t count{1};
  std::array<Slot, 8> slots{};
};
class Client {
 public:
  std::array<Frame, 2> frames{};
  unsigned calls{0};
  Frame today_slot_frame() { return frames[(calls++) % 2]; }
};
int main() {
  Client client;
  client.frames[0].slots[0] = {600, 660, 2};
  client.frames[1].slots[0] = {1200, 1260, 3};
  lv_obj_t first{}, second{};
  lv_obj_t *segments[] = {&first, &second};
  usp_outage_segments::render(client, segments, 18, 360, true);
  assert(client.calls == 1);
  assert(first.x == 168 && first.width == 15 && first.color == 0xDC3545);
  assert(!first.hidden && second.hidden);
  usp_outage_segments::render(client, segments, 18, 360, true);
  assert(client.calls == 2);
  assert(first.x == 318 && first.width == 15 && first.color == 0xFACC15);
  client.frames[0].valid = false;
  usp_outage_segments::render(client, segments, 18, 360, true);
  assert(first.hidden && second.hidden && client.calls == 3);
  std::puts("R43305_OUTAGE_RENDER=PASS one_frame_per_paint no_mixed_intervals");
}
