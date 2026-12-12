#pragma once
#include <cerrno>
#include "esp_http_client.h"

namespace usp_shelly_transport {
// Conservative classification of an initial TCP connection failure.
// This is not proof of a power outage; inference also requires healthy LAN
// and continuous observations of a previously identified configured meter.
inline bool initial_connect_failed(int error, int code, int socket_error,
                                   bool overflow) {
  return error == ESP_ERR_HTTP_CONNECT && code <= 0 && !overflow &&
         (socket_error == ETIMEDOUT || socket_error == EHOSTUNREACH ||
          socket_error == ECONNREFUSED);
}
inline bool meter_unreachable(bool identity_request_ok, bool connect_failed,
                              bool auth_required, bool online) {
  return online && !identity_request_ok && connect_failed && !auth_required;
}
} // namespace usp_shelly_transport
