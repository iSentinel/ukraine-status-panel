#include "usp_stable_threat_markers.h"
#include <array>
#include <cassert>
#include <cstdio>
using namespace usp_stable_threat_markers;

size_t changed(const Cache::Commands &commands, Operation value) {
  size_t total=0;
  for (const auto &item : commands)
    if (item.operation == value) ++total;
  return total;
}

void capacity_case() {
  Cache cache;
  std::array<Marker, CAPACITY> entries{};
  for (size_t index = 0; index < entries.size(); ++index)
    entries[index] = {static_cast<uint32_t>(200 + index),
                      static_cast<int16_t>(100 + index),
                      static_cast<int16_t>(50 + index),
                      static_cast<int16_t>(index * 30), 1, 1, 0xAA, 0xAA};
  auto result = cache.update(entries.data(), entries.size());
  assert(changed(result, Operation::DRAW) == CAPACITY);
  std::reverse(entries.begin(), entries.end());
  result = cache.update(entries.data(), entries.size());
  assert(changed(result, Operation::DRAW) == 0);
  result = cache.update(entries.data(), entries.size() - 3);
  assert(changed(result, Operation::HIDE) == 3);
  result = cache.update(entries.data(), entries.size());
  assert(changed(result, Operation::DRAW) == 3);
  entries[0].heading += 360;
  result = cache.update(entries.data(), entries.size());
  assert(changed(result, Operation::DRAW) == 0);
}

int main() {
  capacity_case();
  Cache cache;
  Marker a{101, 120, 200, 359, 1, 1, 0xAA, 0xAA};
  Marker b{102, 240, 110, 0, 2, 1, 0xBB, 0xBB};
  std::array<Marker,2> points{{a,b}};
  auto frame=cache.update(points.data(),points.size());
  assert(changed(frame,Operation::DRAW)==2);
  frame=cache.update(points.data(),points.size());
  assert(changed(frame,Operation::DRAW)==0 && changed(frame,Operation::HIDE)==0);
  std::swap(points[0],points[1]);
  frame=cache.update(points.data(),points.size());
  assert(changed(frame,Operation::DRAW)==0 && changed(frame,Operation::HIDE)==0);
  points[0].heading=360;
  frame=cache.update(points.data(),points.size());
  assert(changed(frame,Operation::DRAW)==0);
  points[1].x+=12;
  frame=cache.update(points.data(),points.size());
  assert(changed(frame,Operation::DRAW)==1);
  points[1].border=0x22D3EE;
  frame=cache.update(points.data(),points.size());
  assert(changed(frame,Operation::DRAW)==1);
  points[0].kind=3;
  frame=cache.update(points.data(),points.size());
  assert(changed(frame,Operation::DRAW)==1);
  frame=cache.update(points.data(),1);
  assert(changed(frame,Operation::HIDE)==1);
  frame=cache.update(points.data(),1);
  assert(changed(frame,Operation::HIDE)==0);
  frame=cache.update(nullptr,0);
  assert(changed(frame,Operation::HIDE)==1);
  frame=cache.update(nullptr,0);
  assert(changed(frame,Operation::HIDE)==0);
  frame=cache.update(points.data(),2);
  assert(changed(frame,Operation::DRAW)==2);
  cache.reset();
  frame=cache.update(points.data(),2);
  assert(changed(frame,Operation::DRAW)==2);
  std::puts("R43307_STABLE_MARKERS=PASS unchanged_reorder_movement_color_type_heading_wrap_hide_restore");
}
