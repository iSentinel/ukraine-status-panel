#include "usp_lcd_freertos_mailbox.h"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <thread>

int main() {
  usp::LcdSnapshotMailbox mailbox;
  char initial[48]{'X'};
  assert(!mailbox.copy(initial, sizeof(initial)));
  assert(initial[0] == '\0');
  assert(!mailbox.copy(nullptr, sizeof(initial)));
  assert(!mailbox.copy(initial, 2));
  std::atomic<bool> done{false};
  std::atomic<unsigned> reads{0};
  std::thread writer([&]() {
    usp::LcdTaskSnapshot snapshot;
    for (unsigned i = 0; i < 100000; ++i) {
      snapshot.accept_page(i % 2);
      assert(mailbox.publish(snapshot));
    }
    done.store(true, std::memory_order_release);
  });
  std::thread reader([&]() {
    do {
      char buffer[48]{};
      if (!mailbox.copy(buffer, sizeof(buffer))) continue;
      unsigned epoch = 0, count = 0, exhausted = 2;
      assert(std::sscanf(buffer, "v1:%u:%u:%u", &epoch,
                         &count, &exhausted) == 3);
      assert(epoch == count && exhausted == 0 && count <= 99999);
      reads.fetch_add(1, std::memory_order_relaxed);
    } while (!done.load(std::memory_order_acquire) ||
             reads.load(std::memory_order_relaxed) < 100000);
  });
  writer.join();
  reader.join();
  char final[48]{};
  assert(mailbox.copy(final, sizeof(final)));
  assert(std::strcmp(final, "v1:99999:99999:0") == 0);
  std::printf("FREERTOS_MAILBOX_HOST=PASS writes=100000 reads=%u\n",
              reads.load());
}
