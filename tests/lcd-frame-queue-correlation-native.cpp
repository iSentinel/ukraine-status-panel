#include "usp_lcd_frame_static_queue.h"

#include <cassert>
#include <cstdint>
#include <iostream>
#include <string>

using usp_lcd_trace::FrameEvent;
using usp_lcd_trace::StaticIsrFrameQueue;

static void emit(StaticIsrFrameQueue<8> &queue) {
  FrameEvent event{};
  while (queue.pop_task(event)) {
    std::cout << "event," << event.frame_id << ","
              << int(event.event_kind) << "," << event.tick << "\n";
  }
}

static void normal() {
  StaticIsrFrameQueue<8> queue;
  BaseType_t woken = pdFALSE;
  assert(queue.setup_task());
  for (uint32_t id = 1; id <= 3; ++id) {
    for (uint8_t kind = 1; kind <= 3; ++kind) {
      assert(queue.push_isr({id, id * 100 + kind, kind}, &woken));
      emit(queue);
    }
  }
  std::cout << "lost," << queue.lost_task() << "\n";
}

static void early_ready() {
  StaticIsrFrameQueue<8> queue;
  BaseType_t woken = pdFALSE;
  assert(queue.setup_task());
  uint32_t tick = 100;
  for (uint8_t kind : {1U, 3U, 2U}) {
    assert(queue.push_isr({1, ++tick, kind}, &woken));
    emit(queue);
  }
  std::cout << "lost," << queue.lost_task() << "\n";
}

static void overflow() {
  StaticIsrFrameQueue<8> queue;
  BaseType_t woken = pdFALSE;
  assert(queue.setup_task());
  for (uint32_t step = 0; step < 9; ++step) {
    const auto id = uint32_t(step / 3 + 1);
    const auto kind = uint8_t(step % 3 + 1);
    const bool accepted = queue.push_isr(
        {id, uint32_t(101 + step), kind}, &woken);
    assert(accepted == (step != 8));
  }
  emit(queue);
  assert(queue.lost_task() == 1);
  std::cout << "lost," << queue.lost_task() << "\n";
}

int main(int argc, char **argv) {
  assert(argc == 2);
  const std::string mode(argv[1]);
  if (mode == "normal") normal();
  else if (mode == "early") early_ready();
  else if (mode == "overflow") overflow();
  else return 2;
  return 0;
}
