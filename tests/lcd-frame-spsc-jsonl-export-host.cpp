// Strictly synthetic, host-only queue-to-JSONL export fixture.
#include "lcd_frame_spsc_handoff.h"

#include <cstdint>
#include <iostream>
#include <string>

using usp_lcd_future::EventKind;
using usp_lcd_future::FrameEvent;
using usp_lcd_future::FrameEventSpsc;

const char *kind_name(EventKind kind) {
  switch (kind) {
    case EventKind::SUBMIT: return "submit";
    case EventKind::HARDWARE_COMPLETE: return "hw_complete";
    case EventKind::LVGL_READY: return "lvgl_ready";
    case EventKind::RGB_RESTART: return "rgb_restart";
  }
  return "invalid";
}

bool fill_queue(FrameEventSpsc &queue, bool overflow) {
  if (overflow) {
    for (uint32_t i = 1; i <= 80; ++i)
      queue.push(FrameEvent{i, i, i, EventKind::SUBMIT});
    return queue.dropped_events() == 16;
  }
  return queue.push(FrameEvent{0, 1, 1, EventKind::SUBMIT}) &&
         queue.push(FrameEvent{1, 1, 2, EventKind::HARDWARE_COMPLETE}) &&
         queue.push(FrameEvent{2, 1, 3, EventKind::LVGL_READY});
}

int main(int argc, char **argv) {
  if (argc != 2) return 2;
  const std::string mode(argv[1]);
  if (mode != "complete" && mode != "overflow") return 2;
  FrameEventSpsc queue;
  if (!fill_queue(queue, mode == "overflow")) return 3;
  std::cout << R"({"kind":"meta","schema":1,"source":"device_readonly","read_only":true})"
            << '\n';
  uint32_t count = 0;
  FrameEvent event{};
  while (queue.pop(event)) {
    std::cout << R"({"kind":"event","frame_id":)" << event.frame_id
              << R"(,"event":")" << kind_name(event.kind)
              << R"(","timestamp_utc":"2026-11-08T00:00:00Z"})"
              << '\n';
    ++count;
  }
  std::cout << R"({"kind":"summary","status":"CAPTURED_NOT_VISUAL_ACCEPTANCE","read_only":true,"events":)"
            << count << R"(,"dropped_events":)"
            << queue.dropped_events()
            << R"(,"capture_complete":)"
            << (queue.complete_capture() ? "true" : "false")
            << "}\n";
  return 0;
}
