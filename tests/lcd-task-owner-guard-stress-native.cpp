#include "usp_lcd_task_owner_guard.h"
#include <array>
#include <atomic>
#include <cassert>
#include <cstdio>
#include <thread>

int main() {
  usp::LcdGuardedPagePublisher guarded;
  assert(guarded.bind_current_task());
  std::atomic<bool> done{false};
  std::atomic<unsigned> denied{0};
  std::array<unsigned, 2> accepted{};
  std::thread intruder([&]() {
    for (unsigned i = 0; i < 10000; ++i) {
      if (!guarded.show(7)) denied.fetch_add(1);
    }
  });
  std::array<std::thread, 2> readers;
  for (unsigned n = 0; n < 2; ++n) {
    readers[n] = std::thread([&, n]() {
      unsigned previous = 0;
      unsigned samples = 0;
      do {
        char buffer[48]{};
        if (!guarded.read(buffer, sizeof(buffer))) continue;
        unsigned epoch = 0, count = 0, exhausted = 2;
        assert(std::sscanf(buffer, "v1:%u:%u:%u",
                           &epoch, &count, &exhausted) == 3);
        assert(epoch == count && exhausted == 0);
        assert(count >= previous && count <= 99999);
        previous = count;
        ++samples;
      } while (!done.load(std::memory_order_acquire)
               || samples < 100000);
      accepted[n] = samples;
    });
  }
  for (unsigned i = 0; i < 100000; ++i) {
    assert(guarded.show(i % 2));
  }
  done.store(true, std::memory_order_release);
  intruder.join();
  for (auto &reader : readers) reader.join();
  assert(denied.load() == 10000);
  char final[48]{};
  assert(guarded.read(final, sizeof(final)));
  unsigned epoch = 0, count = 0, exhausted = 2;
  assert(std::sscanf(final, "v1:%u:%u:%u",
                     &epoch, &count, &exhausted) == 3);
  assert(epoch == 99999 && count == 99999 && exhausted == 0);
  std::printf("TASK_OWNER_GUARD_CONCURRENCY=PASS "
              "writes=100000 refused=10000 readers=%u,%u\n",
              accepted[0], accepted[1]);
}
