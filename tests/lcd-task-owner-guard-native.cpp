#include "usp_lcd_task_owner_guard.h"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <thread>

int main() {
  usp::LcdGuardedPagePublisher publisher;
  char text[48]{};
  assert(!publisher.show(0));
  assert(!publisher.read(text, sizeof(text)));
  assert(publisher.bind_current_task());
  assert(!publisher.show(9, false));
  assert(!publisher.read(text, sizeof(text)));
  assert(publisher.show(0));
  assert(publisher.read(text, sizeof(text)));
  assert(std::strcmp(text, "v1:0:0:0") == 0);
  assert(publisher.show(1));
  assert(publisher.show(0));
  assert(publisher.read(text, sizeof(text)));
  assert(std::strcmp(text, "v1:2:2:0") == 0);
  std::atomic<bool> foreign_rejected{false};
  std::atomic<bool> foreign_read{false};
  std::thread other([&]() {
    bool failed_to_bind = !publisher.bind_current_task();
    bool failed_to_write = !publisher.show(2);
    char copied[48]{};
    bool read_ok = publisher.read(copied, sizeof(copied));
    foreign_read = read_ok &&
                   std::strcmp(copied, "v1:2:2:0") == 0;
    foreign_rejected = failed_to_bind && failed_to_write;
  });
  other.join();
  assert(foreign_rejected && foreign_read);
  assert(publisher.show(3));
  assert(publisher.read(text, sizeof(text)));
  assert(std::strcmp(text, "v1:3:3:0") == 0);
  std::puts("LVGL_TASK_OWNER_GUARD_HOST=PASS foreign_producer_denied=1");
}
