#pragma once
// Decides when SvitloBot may be told "the power is on".
//
// The service treats regular pings as "power is on" and reports an outage by
// itself when they stop. So the panel only has to stay silent when it cannot
// confirm the power. It never sends a separate "power is off" message: a
// delayed one could hide the return of the power for a long time.

#include <cstdint>

namespace esphome::usp_svitlobot {

class PowerGate {
 public:
  // Shelly is read every 10 seconds; three missed readings are too old.
  static constexpr uint64_t FRESH_MS = 35000;
  // Power must be seen this long before the first ping after an outage.
  static constexpr uint64_t SETTLE_MS = 20000;

  /** Remember one reading. Pass false for "off" and for "not known". */
  void observe(bool mains_on, uint64_t now) {
    if (!mains_on) {
      this->on_ = false;
      return;
    }
    if (!this->on_ || now - this->last_ms_ > FRESH_MS) this->since_ms_ = now;
    this->on_ = true;
    this->last_ms_ = now;
  }

  bool open(uint64_t now) const {
    return this->on_ && now - this->last_ms_ <= FRESH_MS &&
           this->last_ms_ - this->since_ms_ >= SETTLE_MS;
  }

 private:
  bool on_{false};
  uint64_t since_ms_{0};
  uint64_t last_ms_{0};
};

}  // namespace esphome::usp_svitlobot
