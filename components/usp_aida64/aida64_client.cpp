#include "aida64_client.h"

#include "esphome/components/network/util.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

#include "lwip/inet.h"
#include "lwip/sockets.h"

#include <cerrno>

namespace esphome::usp_aida64 {

static const char *const TAG = "usp.aida64";
// HTTP 1.0 keeps the answer simple: no parts with a length in front.
static constexpr char REQUEST[] =
    "GET /sse HTTP/1.0\r\nAccept: text/event-stream\r\n\r\n";
static constexpr size_t REQUEST_SIZE = sizeof(REQUEST) - 1;

/// True when the last call only says "not ready yet".
static bool not_ready() {
  return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINPROGRESS ||
         errno == EALREADY || errno == ENOTCONN;
}

void TcpPort::set_address(uint32_t address, uint16_t port) {
  this->close();
  this->address_ = address;
  this->port_ = port;
}

Connect TcpPort::begin() {
  this->close();
  this->socket_ = lwip_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (this->socket_ < 0) return Connect::FAILED;
  const int flags = lwip_fcntl(this->socket_, F_GETFL, 0);
  if (flags < 0 || lwip_fcntl(this->socket_, F_SETFL, flags | O_NONBLOCK) < 0)
    return Connect::FAILED;
  sockaddr_in target{};
  target.sin_family = AF_INET;
  target.sin_port = htons(this->port_);
  target.sin_addr.s_addr = this->address_;
  const int result = lwip_connect(
      this->socket_, reinterpret_cast<sockaddr *>(&target), sizeof(target));
  if (result != 0 && !not_ready()) return Connect::FAILED;
  return Connect::PENDING;
}

Connect TcpPort::poll() {
  // Sending fails with "not ready" until the connection is open.
  const int sent = lwip_send(this->socket_, REQUEST + this->sent_,
                             REQUEST_SIZE - this->sent_, MSG_DONTWAIT);
  if (sent < 0) return not_ready() ? Connect::PENDING : Connect::FAILED;
  this->sent_ += static_cast<size_t>(sent);
  return this->sent_ == REQUEST_SIZE ? Connect::READY : Connect::PENDING;
}

size_t TcpPort::read(uint8_t *out, size_t capacity) {
  if (!this->connected()) return 0;
  const int count = lwip_recv(this->socket_, out, capacity, MSG_DONTWAIT);
  if (count > 0) return static_cast<size_t>(count);
  // Zero bytes mean that the computer has closed the connection.
  this->failed_ = count == 0 || !not_ready();
  return 0;
}

void TcpPort::close() {
  if (this->socket_ >= 0) lwip_close(this->socket_);
  this->socket_ = -1;
  this->sent_ = 0;
  this->failed_ = false;
}

void Aida64Client::set_address(const std::string &host, uint16_t port) {
  // Only an IPv4 address: looking up a name would stop the whole panel.
  const uint32_t address = ipaddr_addr(host.c_str());
  this->session_.service(millis(), false, this->port_);
  this->port_.set_address(address == IPADDR_NONE ? 0 : address, port);
}

bool Aida64Client::fresh() const { return this->session_.fresh(millis()); }

void Aida64Client::loop() {
  const bool before = this->fresh();
  const bool active = this->enabled_ && this->port_.has_address() &&
                      network::is_connected();
  this->session_.service(millis(), active, this->port_);
  if (this->fresh() != before)
    ESP_LOGI(TAG, "Readings of the computer: %s", before ? "stopped" : "arrive");
}

void Aida64Client::dump_config() {
  ESP_LOGCONFIG(TAG, "AIDA64 client");
  ESP_LOGCONFIG(TAG, "  Enabled: %s", YESNO(this->enabled_));
  ESP_LOGCONFIG(TAG, "  Address set: %s", YESNO(this->port_.has_address()));
}

}  // namespace esphome::usp_aida64
