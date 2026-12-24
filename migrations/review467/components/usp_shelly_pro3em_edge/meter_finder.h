#pragma once
// Finding the meter again when the router gave it another address.
//
// A Shelly answers in the home network to its own name, for example
// "shellypro3em-0123456789ab.local". The panel learns this name while the
// connection works. When the meter is silent for a while, it asks the network
// for the address of that name. This file only decides when to ask.

#include <cstdint>
#include <string>

namespace esphome::usp_shelly_pro3em_edge {

/** Only the name of a Pro 3EM: the model and 12 hexadecimal digits. */
inline bool meter_name_valid(const std::string &name) {
  static const std::string MODEL = "shellypro3em-";
  if (name.size() != MODEL.size() + 12 || name.rfind(MODEL, 0) != 0) return false;
  return name.find_first_not_of("0123456789abcdef", MODEL.size()) ==
         std::string::npos;
}

/** Says once a minute "search now" while the meter does not answer. */
class MeterFinder {
 public:
  static constexpr uint32_t PAUSE_MS = 60000;

  /// `online`: the panel has Wi-Fi. `answered`: any reply from the address.
  bool due(bool online, bool answered, uint32_t now) {
    if (!online || answered) {
      this->waiting_ = false;
      return false;
    }
    if (!this->waiting_) {
      this->waiting_ = true;
      this->since_ = now;
      return false;
    }
    if (now - this->since_ < PAUSE_MS) return false;
    this->since_ = now;
    return true;
  }

 private:
  bool waiting_{false};
  uint32_t since_{0};
};

}  // namespace esphome::usp_shelly_pro3em_edge
