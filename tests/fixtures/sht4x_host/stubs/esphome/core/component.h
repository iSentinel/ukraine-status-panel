#pragma once
#include <functional>
#include <string>
#include <utility>
#include <cstdint>
namespace esphome {
class PollingComponent {
 public:
  virtual ~PollingComponent() = default;
  virtual void setup() {}
  virtual void dump_config() {}
  virtual void update() {}
  void status_set_warning(const char *text) { warning_ = text; }
  void status_clear_warning() { warning_.clear(); }
  const std::string &warning() const { return warning_; }
  void set_timeout(uint32_t, std::function<void()> callback) {
    callback();
  }
 private:
  std::string warning_{};
};
}  // namespace esphome
