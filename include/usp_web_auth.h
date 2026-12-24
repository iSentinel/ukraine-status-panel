#pragma once

// Optional Web UI password.
//
// The panel ships without a Web UI password. The owner may set one later
// from the Web UI. This helper is the only place that turns the stored
// password into live credentials, so boot, "New Web Password" and the
// local LCD reset all behave the same way.
//
// How it works: every Web handler is wrapped by the authentication layer
// once a username has been set (even an empty one). An empty username
// lets every request through. A non-empty username plus a password asks
// the browser for HTTP Digest credentials. Because the wrapper is always
// present, a new password takes effect at once, without a restart.

#include <string>

#include "esphome/components/web_server_base/web_server_base.h"

namespace usp_web_auth {

// Fixed login name shown by the browser prompt once a password is set.
inline constexpr const char *kUsername = "admin";

/// Returns true when the stored password means "no password".
inline bool is_open(const std::string &password) { return password.empty(); }

/// Applies the stored password to the running Web server.
///
/// An empty password opens the Web UI. Any other value requires
/// "admin" plus that password. Safe to call before the server starts.
inline void apply(const std::string &password) {
  auto *server = esphome::web_server_base::global_web_server_base;
  if (server == nullptr) return;
  // An empty username makes the auth layer accept every request.
  server->set_auth_username(is_open(password) ? "" : kUsername);
  server->set_auth_password(password.c_str());
}

}  // namespace usp_web_auth
