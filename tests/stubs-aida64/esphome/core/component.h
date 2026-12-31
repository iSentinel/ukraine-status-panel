#pragma once
namespace esphome {
namespace setup_priority { constexpr float AFTER_WIFI = 200.0F; }
struct Component {
  virtual ~Component() = default;
  virtual void loop() {}
  virtual void dump_config() {}
  virtual float get_setup_priority() const { return 0; }
};
}  // namespace esphome
