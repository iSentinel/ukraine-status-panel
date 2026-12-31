#pragma once
// One connection to AIDA64: opens it, reads it and tries again later.
//
// Taken from USP Mini (src/MiniAida64Session.h). Readings older than 15
// seconds are never shown. After a failure the wait grows: 5, 10, 20 and
// then always 30 seconds, so a computer that is off costs almost nothing.
//
// Plain C++: the network is behind Port, so all of this is tested on a
// computer (tests/aida64-native.cpp).
#include "aida64_fps.h"

#include <algorithm>

namespace esphome::usp_aida64 {

enum class Link : uint8_t { OFF, WAITING, CONNECTING, STREAMING };
enum class Problem : uint8_t { NONE, CONNECT, TIMEOUT, CLOSED, STALE, RELOAD };
enum class Connect : uint8_t { PENDING, READY, FAILED };

/// The network. No call may wait for the computer.
class Port {
 public:
  /// Start to connect.
  virtual Connect begin() = 0;
  /// Go on connecting. READY means: the request has been sent.
  virtual Connect poll() = 0;
  /// Read what is there now, zero bytes when there is nothing.
  virtual size_t read(uint8_t *out, size_t capacity) = 0;
  virtual bool connected() = 0;
  virtual void close() = 0;

 protected:
  ~Port() = default;
};

class Session {
 public:
  static constexpr uint32_t STALE_MS = 15000;
  static constexpr uint32_t CONNECT_MS = 3000;
  static constexpr uint32_t RETRY_MS = 5000;
  static constexpr uint32_t MAX_RETRY_MS = 30000;
  static constexpr size_t READ_BUDGET = 512;  // bytes in one step

  /// One short step. Call it often.
  void service(uint32_t now, bool enabled, Port &port) {
    if (!enabled) {
      if (this->link_ != Link::OFF) this->reset_(port);
      this->clear_failures_();
      this->link_ = Link::OFF;
      return;
    }
    if (this->link_ == Link::OFF ||
        (this->link_ == Link::WAITING && now - this->since_ >= this->delay_ms_)) {
      this->since_ = now;
      this->link_ = Link::CONNECTING;
      this->advance_(now, port, port.begin());
    } else if (this->link_ == Link::CONNECTING) {
      if (now - this->since_ >= CONNECT_MS) this->retry_(now, port, Problem::TIMEOUT);
      else this->advance_(now, port, port.poll());
    }
    if (this->link_ == Link::STREAMING) this->receive_(now, port);
  }

  bool fresh(uint32_t now) const {
    return this->sample_.valid && now - this->sample_ms_ < STALE_MS;
  }
  const Aida64Sample &sample() const { return this->sample_; }
  const Aida64FpsHistory &fps() const { return this->fps_; }
  Link link() const { return this->link_; }
  Problem problem() const { return this->problem_; }

 private:
  void receive_(uint32_t now, Port &port) {
    if (!port.connected()) return this->retry_(now, port, Problem::CLOSED);
    if (now - this->since_ >= STALE_MS) return this->retry_(now, port, Problem::STALE);
    uint8_t buffer[128];
    for (size_t left = READ_BUDGET; left > 0;) {
      const size_t count = port.read(buffer, std::min(left, sizeof(buffer)));
      if (count == 0) break;
      left -= count;
      for (size_t i = 0; i < count; ++i)
        if (!this->feed_(now, static_cast<char>(buffer[i])))
          return this->retry_(now, port, Problem::RELOAD);
    }
    if (!port.connected()) this->retry_(now, port, Problem::CLOSED);
  }

  /// False when AIDA64 asks to connect again.
  bool feed_(uint32_t now, char c) {
    if (this->parser_.feed(c, this->sample_)) {
      this->since_ = this->sample_ms_ = now;
      this->clear_failures_();
      this->fps_.update(now, this->sample_);
    }
    return c != '\n' || !this->parser_.takeReload();
  }

  void reset_(Port &port) {
    port.close();
    this->parser_.reset();
    this->sample_ = {};
    this->fps_.clear();
  }

  // An open connection does not prove that readings arrive. So the wait
  // starts from the beginning only after a good reading.
  void clear_failures_() {
    this->delay_ms_ = 0;
    this->problem_ = Problem::NONE;
  }

  void retry_(uint32_t now, Port &port, Problem why) {
    this->problem_ = why;
    this->delay_ms_ = this->delay_ms_ == 0
        ? RETRY_MS : std::min(this->delay_ms_ * 2, MAX_RETRY_MS);
    this->reset_(port);
    this->since_ = now;
    this->link_ = Link::WAITING;
  }

  void advance_(uint32_t now, Port &port, Connect result) {
    if (result == Connect::FAILED) {
      this->retry_(now, port, Problem::CONNECT);
    } else if (result == Connect::READY) {
      this->link_ = Link::STREAMING;
      this->since_ = now;
    }
  }

  Aida64Stream parser_{true};
  Aida64Sample sample_;
  Aida64FpsHistory fps_;
  uint32_t since_{0};      // start of the wait, the connecting or the silence
  uint32_t sample_ms_{0};  // when the last good reading arrived
  uint32_t delay_ms_{0};
  Problem problem_{Problem::NONE};
  Link link_{Link::OFF};
};

}  // namespace esphome::usp_aida64
