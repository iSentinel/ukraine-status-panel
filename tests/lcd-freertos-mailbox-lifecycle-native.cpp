#include "usp_lcd_freertos_mailbox.h"
#include <cassert>
#include <cstdio>
#include <cstring>

int main() {
  usp::LcdSnapshotMailbox mailbox;
  usp::LcdTaskSnapshot snapshot;
  char buffer[48]{};
  assert(!mailbox.publish(snapshot));
  assert(!mailbox.copy(buffer, sizeof(buffer)));
  assert(buffer[0] == '\0');
  assert(!mailbox.copy(nullptr, sizeof(buffer)));
  assert(!mailbox.copy(buffer, 0));
  buffer[0] = 'S';
  assert(!mailbox.copy(buffer, 2));
  assert(buffer[0] == '\0');
  assert(!snapshot.accept_page(0));
  assert(mailbox.publish(snapshot));
  assert(mailbox.copy(buffer, sizeof(buffer)));
  assert(std::strcmp(buffer, "v1:0:0:0") == 0);
  assert(snapshot.accept_page(1));
  assert(mailbox.publish(snapshot));
  assert(mailbox.copy(buffer, sizeof(buffer)));
  assert(std::strcmp(buffer, "v1:1:1:0") == 0);
  usp::LcdSnapshotMailbox rebooted;
  buffer[0] = 'X';
  assert(!rebooted.copy(buffer, sizeof(buffer)));
  assert(buffer[0] == '\0');
  std::puts("FREERTOS_MAILBOX_LIFECYCLE_HOST=PASS cases=12");
}
