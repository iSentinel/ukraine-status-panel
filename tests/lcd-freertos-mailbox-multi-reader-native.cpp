// Future-only FreeRTOS mailbox validated with an STL mutex stub on host.
#include "usp_lcd_freertos_mailbox.h"
#include <array>
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <thread>

int main() {
  usp::LcdSnapshotMailbox mailbox;
  std::atomic<bool> finished{false};
  std::array<unsigned, 2> observations{};
  std::thread writer([&]() {
    usp::LcdTaskSnapshot value;
    for (unsigned i = 0; i < 100000; ++i) {
      value.accept_page(i % 2);
      assert(mailbox.publish(value));
      if (i % 1024 == 0) std::this_thread::yield();
    }
    finished.store(true, std::memory_order_release);
  });
  std::array<std::thread, 2> readers;
  for (unsigned index = 0; index < 2; ++index) {
    readers[index] = std::thread([&, index]() {
      unsigned prior = 0;
      unsigned samples = 0;
      do {
        char text[48]{};
        if (!mailbox.copy(text, sizeof(text))) continue;
        unsigned epoch = 0, count = 0, exhausted = 2;
        assert(std::sscanf(text, "v1:%u:%u:%u",
                           &epoch, &count, &exhausted) == 3);
        assert(epoch == count && count <= 99999 && exhausted == 0);
        assert(count >= prior);
        prior = count;
        ++samples;
        if (samples % 4096 == 0) std::this_thread::yield();
      } while (!finished.load(std::memory_order_acquire)
               || samples < 100000);
      observations[index] = samples;
    });
  }
  writer.join();
  for (auto &reader : readers) reader.join();
  char final[48]{};
  assert(mailbox.copy(final, sizeof(final)));
  assert(std::strcmp(final, "v1:99999:99999:0") == 0);
  usp::LcdSnapshotMailbox after_reboot;
  char blank[48]{'X'};
  assert(!after_reboot.copy(blank, sizeof(blank)));
  assert(blank[0] == '\0');
  std::printf(
      "FREERTOS_MAILBOX_MULTIREADER_HOST=PASS reads=%u,%u writes=100000\n",
      observations[0], observations[1]);
}
