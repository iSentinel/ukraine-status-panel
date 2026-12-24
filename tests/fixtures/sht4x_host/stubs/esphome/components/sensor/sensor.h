#pragma once
#include <limits>
namespace esphome::sensor {
class Sensor {
 public:
  void publish_state(float value) {
    this->state = value;
    ++this->publishes;
  }
  float state = std::numeric_limits<float>::quiet_NaN();
  unsigned publishes{0};
};
}  // namespace esphome::sensor
