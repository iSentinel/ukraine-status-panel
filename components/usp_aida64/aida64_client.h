#pragma once
// Reads the sensors of a computer from the program AIDA64 (RemoteSensor).
#include "aida64_session.h"

#include "esphome/core/component.h"

#include <string>

namespace esphome::usp_aida64 {

/// Plain connection to the computer in the home network. Never waits.
class TcpPort final : public Port {
 public:
  void set_address(uint32_t address, uint16_t port);
  bool has_address() const { return this->address_ != 0 && this->port_ != 0; }

  Connect begin() override;
  Connect poll() override;
  size_t read(uint8_t *out, size_t capacity) override;
  bool connected() override { return this->socket_ >= 0 && !this->failed_; }
  void close() override;

 private:
  uint32_t address_{0};  // IPv4 as the network code stores it
  uint16_t port_{0};
  int socket_{-1};
  size_t sent_{0};       // bytes of the request that are already sent
  bool failed_{false};
};

class Aida64Client : public Component {
 public:
  void loop() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::AFTER_WIFI; }

  /// The settings. A change closes the connection and opens a new one.
  void set_enabled(bool enabled) { this->enabled_ = enabled; }
  void set_address(const std::string &host, uint16_t port);

  bool enabled() const { return this->enabled_; }
  bool has_address() const { return this->port_.has_address(); }
  bool fresh() const;
  const Session &session() const { return this->session_; }

 private:
  TcpPort port_;
  Session session_;
  bool enabled_{false};
};

}  // namespace esphome::usp_aida64
