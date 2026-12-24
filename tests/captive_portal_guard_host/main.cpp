// Checks that the setup access point handler is asked before every other
// Web UI handler, whether it is added before or after the server starts.
#include "web_server_base.h"
#include <cassert>
#include <cstdio>

using esphome::web_server_base::WebServerBase;

namespace {

/// A handler that does nothing; only its position in the list matters.
struct Probe : AsyncWebHandler {};

// The server lives for the whole program, as on the panel. Static objects
// keep the leak checker quiet about the server that is never deleted.

/// Added before the server starts: init() must keep the portal in front.
void added_before_start() {
  static WebServerBase base;
  base.set_auth_username("admin");
  base.set_auth_password("synthetic-fixture");
  static Probe web_ui, portal;
  base.add_handler(&web_ui);
  base.add_first_handler_without_auth(&portal);
  base.init();
  const auto &order = base.get_server()->handlers;
  assert(order.size() == 2);
  // The portal is first and is not wrapped in the password check.
  assert(order.front() == &portal);
  assert(order.back() != &web_ui);  // the Web UI handler is password-protected
}

/// Added while the server runs: it must still go to the front.
void added_after_start() {
  static WebServerBase base;
  static Probe web_ui, later_ui, portal;
  base.add_handler(&web_ui);
  base.init();
  base.add_handler(&later_ui);
  base.add_first_handler_without_auth(&portal);
  const auto &order = base.get_server()->handlers;
  assert(order.size() == 3);
  assert(order[0] == &portal);
  assert(order[1] == &web_ui);
  assert(order[2] == &later_ui);
}

}  // namespace

int main() {
  added_before_start();
  added_after_start();
  std::puts("CAPTIVE_PORTAL_GUARD_ORDER=PASS cases=2");
  return 0;
}
