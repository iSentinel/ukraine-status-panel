// Checks of the rules for updates from GitHub (include/usp_online_update.h).
#include "usp_online_update.h"

#include <cassert>
#include <cstdio>

using namespace usp_online_update;

/// The owner's choice wins; without one the version decides.
static void check_channel() {
  assert(channel(-1, "0.115.483") == Channel::STABLE);
  assert(channel(-1, "0.115.483-beta.1") == Channel::BETA);
  assert(channel(0, "0.115.483-beta.1") == Channel::STABLE);
  assert(channel(1, "0.115.483") == Channel::BETA);
  const std::string file = folder(Channel::BETA) + "usp-0.115.484.ota.bin";
  assert(from_channel(file, Channel::BETA));
  assert(!from_channel(file, Channel::STABLE));
  assert(!from_channel("https://example.com/usp.ota.bin", Channel::BETA));
  assert(!from_channel("", Channel::STABLE));
}

/// Only a newer version of this product is offered.
static void check_offer() {
  const std::string now = "0.115.483-beta.1";
  assert(offered(PRODUCT, "0.115.483-beta.2", now));
  assert(offered(PRODUCT, "0.115.483-beta.10", "0.115.483-beta.9"));
  assert(offered(PRODUCT, "0.115.483", now));
  assert(offered(PRODUCT, "0.116.0", now));
  assert(!offered(PRODUCT, now, now));
  assert(!offered(PRODUCT, "0.115.482", now));
  assert(!offered(PRODUCT, "0.115.483-beta.1", "0.115.483"));
  assert(!offered("Other panel", "0.116.0", now));
  assert(!offered(PRODUCT, "", now));
  assert(!offered(PRODUCT, "new", now));
}

/// Every situation has its own line in the window.
static void check_status() {
  State now;
  assert(status(now, false, false, 0) == Status::WAITING);
  now.requested = true;
  now.asked_ms = 0xFFFFFF00U;  // the millisecond counter starts again from 0
  assert(status(now, false, false, 100) == Status::CHECKING);
  assert(status(now, false, false, 70000) == Status::CHECK_FAILED);
  assert(status(now, true, true, 100) == Status::CHECK_FAILED);
  now.requested = false;
  now.answered = true;
  assert(status(now, false, true, 0) == Status::AVAILABLE);
  assert(status(now, false, false, 0) == Status::CURRENT);
  now.installing = true;
  assert(status(now, false, true, 0) == Status::INSTALLING);
  assert(status(now, true, true, 0) == Status::INSTALL_FAILED);
  now.installing = false;
  now.install_failed = true;
  assert(status(now, true, true, 0) == Status::INSTALL_FAILED);
}

/// No text is missing in any language.
static void check_texts() {
  for (unsigned language = 0; language < 4; ++language) {
    for (unsigned id = 0; id < static_cast<unsigned>(Label::COUNT); ++id)
      assert(label(static_cast<Label>(id), language)[0] != '\0');
    for (unsigned value = 0; value < 7; ++value)
      assert(!status_text(static_cast<Status>(value), "1.2.3", language).empty());
  }
  assert(status_text(Status::AVAILABLE, "1.2.3", 1) == "Есть новая версия 1.2.3");
}

int main() {
  check_channel();
  check_offer();
  check_status();
  check_texts();
  std::puts("ONLINE_UPDATE_NATIVE=PASS");
}
