#include "gt911_touchscreen.h"

#include "esphome/core/helpers.h"
#include "esphome/core/log.h"
#include "esphome/core/gpio.h"

namespace esphome::gt911 {

ESPHOME_LOG_TAG(TAG, "gt911.touchscreen");

static const uint8_t PRIMARY_ADDRESS = 0x5D;    // default I2C address for GT911
static const uint8_t SECONDARY_ADDRESS = 0x14;  // secondary I2C address for GT911
static const uint8_t GET_TOUCH_STATE[2] = {0x81, 0x4E};
static const uint8_t CLEAR_TOUCH_STATE[3] = {0x81, 0x4E, 0x00};
static const uint8_t GET_TOUCHES[2] = {0x81, 0x4F};
static const uint8_t GET_SWITCHES[2] = {0x80, 0x4D};
static const uint8_t GET_MAX_VALUES[2] = {0x80, 0x48};
static const size_t MAX_TOUCHES = 5;  // max number of possible touches reported
static const size_t MAX_BUTTONS = 4;  // max number of buttons scanned

// Reset sequence (Goodix GT911 datasheet): INT held low while RST is released selects address 0x5D, then
// T3 + T4 pass before INT is handed back to the chip as its interrupt output
static constexpr uint32_t RESET_LOW_MS = 10;
static constexpr uint32_t RESET_SETTLE_MS = 5 + 50 + 1;

void GT911Touchscreen::setup() {
  // Project change: settling time after a warm restart or OTA. The GT911 and
  // the Waveshare helper MCU may still hold state from the previous run.
  delay(250);
#ifdef GT911_BUTTON_COUNT
  for (auto &button : this->buttons_)
    button.sensor->publish_initial_state(false);
#endif
  if (this->reset_pin_ != nullptr) {
    setup_output_pin(this->reset_pin_, false);
    if (this->interrupt_pin_ != nullptr) {
      this->interrupt_pin_->setup();
      this->interrupt_pin_->pin_mode(gpio::FLAG_OUTPUT);
      this->interrupt_pin_->digital_write(false);
    }
    this->set_timeout(RESET_LOW_MS, [this] {
      this->reset_pin_->digital_write(true);
      this->set_timeout(RESET_SETTLE_MS, [this] { this->setup_internal_(); });
    });
    return;
  }
  this->setup_internal_();
}

void GT911Touchscreen::setup_internal_() {
  // Expander pins must leave output mode too, or the chip cannot drive its interrupt line
  if (this->interrupt_pin_ != nullptr)
    this->interrupt_pin_->pin_mode(gpio::FLAG_INPUT);

  uint8_t data[4];
  i2c::ErrorCode err = this->write(GET_SWITCHES, sizeof(GET_SWITCHES));
  if (err != i2c::ERROR_OK && this->address_ == PRIMARY_ADDRESS) {
    this->address_ = SECONDARY_ADDRESS;
    err = this->write(GET_SWITCHES, sizeof(GET_SWITCHES));
  }
  if (err == i2c::ERROR_OK) {
    err = this->read(data, 1);
    if (err == i2c::ERROR_OK) {
      ESP_LOGD(TAG, "Switches ADDR: 0x%02X DATA: 0x%02X", this->address_, data[0]);

      // data[0] & 1 == 1  =>  controller uses falling edge  =>  active-low
      // data[0] & 1 == 0  =>  controller uses rising  edge  =>  active-high
      bool active_high = !(data[0] & 1);

      if (this->interrupt_pin_ != nullptr) {
        if (this->interrupt_pin_->is_internal()) {
          // Direct MCU pin: attach a hardware interrupt, no polling needed.
          this->attach_interrupt_(static_cast<InternalGPIOPin *>(this->interrupt_pin_),
                                  active_high ? gpio::INTERRUPT_RISING_EDGE : gpio::INTERRUPT_FALLING_EDGE);
          ESP_LOGD(TAG, "Interrupt pin: hardware interrupt, active %s",
                   active_high ? LOG_STR_LITERAL("HIGH") : LOG_STR_LITERAL("LOW"));
        } else {
          // IO expander pin: no hardware interrupt, the touch state is polled.
          ESP_LOGD(TAG, "Interrupt pin: IO expander polling mode, active %s",
                   active_high ? LOG_STR_LITERAL("HIGH") : LOG_STR_LITERAL("LOW"));
        }
      }
    }
  }

  if (this->x_raw_max_ == 0 || this->y_raw_max_ == 0) {
    // no calibration? Attempt to read the max values from the touchscreen.
    if (err == i2c::ERROR_OK) {
      err = this->write(GET_MAX_VALUES, sizeof(GET_MAX_VALUES));
      if (err == i2c::ERROR_OK) {
        err = this->read(data, sizeof(data));
        if (err == i2c::ERROR_OK) {
          this->x_raw_max_ = encode_value_le<uint16_t>(data);
          this->y_raw_max_ = encode_value_le<uint16_t>(&data[2]);
          if (this->swap_x_y_)
            std::swap(this->x_raw_max_, this->y_raw_max_);
        }
      }
    }
    if (!this->setup_check(err == i2c::ERROR_OK, LOG_STR("Calibration error")))
      return;
  }

  if (!this->setup_check(err == i2c::ERROR_OK))
    return;
  this->setup_done_ = true;
}

// Project change: an I2C failure during a touch cancels that touch (when a
// cancel action is configured), and a frame is published only when it was
// read completely.

/** Record an I2C failure and cancel only an opted-in active touch. */
bool GT911Touchscreen::communication_ok_(i2c::ErrorCode error) {
  if (this->status_comm_check(error == i2c::ERROR_OK))
    return true;
  if (this->cancel_on_error_ && this->was_touched_) {
    // Reset the consumer before the base class publishes the release.
    this->waiting_for_release_ = true;
    this->touch_cancel_trigger_.trigger();
    this->skip_update_ = false;
  }
  return false;
}

/** Read one complete controller frame before publishing any touch points. */
bool GT911Touchscreen::read_touch_data_(uint8_t &state, uint8_t *data) {
  if (!this->communication_ok_(this->write(GET_TOUCH_STATE, sizeof(GET_TOUCH_STATE))))
    return false;
  if (!this->communication_ok_(this->read(&state, 1)))
    return false;
  if (!this->communication_ok_(this->write(CLEAR_TOUCH_STATE, sizeof(CLEAR_TOUCH_STATE))))
    return false;
  const uint8_t count = state & 0x07;
  if ((state & 0x80) == 0 || count > MAX_TOUCHES)
    return false;
  if (!this->communication_ok_(this->write(GET_TOUCHES, sizeof(GET_TOUCHES))))
    return false;
  // count is guaranteed to be 0..5. Also read the key data
  return this->communication_ok_(this->read(data, 8 * count + 1));
}

/** Keep successful touch and key events unchanged; reject incomplete frames. */
void GT911Touchscreen::update_touches() {
  this->skip_update_ = true;  // skip send touch events by default, set to false after successful error checks
  if (!this->setup_done_) {
    return;
  }
  uint8_t state = 0;
  uint8_t data[MAX_TOUCHES + 1][8];  // 8 bytes each for each point, plus extra space for the key byte
  if (!this->read_touch_data_(state, data[0]))
    return;
  const uint8_t count = state & 0x07;
  this->skip_update_ = false;  // All error checks passed, send touch events
  if (this->waiting_for_release_) {
    // A recovered held finger is still the cancelled contact.
    this->waiting_for_release_ = count != 0;
    return;
  }
  for (uint8_t i = 0; i != count; i++) {
    uint16_t id = data[i][0];
    uint16_t x = encode_uint16(data[i][2], data[i][1]);
    uint16_t y = encode_uint16(data[i][4], data[i][3]);
    this->add_raw_touch_position_(id, x, y);
  }
#ifdef GT911_BUTTON_COUNT
  auto keys = data[count][0] & ((1 << MAX_BUTTONS) - 1);
  if (keys != this->button_state_) {
    this->button_state_ = keys;
    for (auto &button : this->buttons_)
      button.sensor->publish_state((keys & (1 << button.index)) != 0);
  }
#endif
}

void GT911Touchscreen::dump_config() {
  ESP_LOGCONFIG(TAG, "GT911 Touchscreen:");
  LOG_I2C_DEVICE(this);
  LOG_PIN("  Interrupt Pin: ", this->interrupt_pin_);
  LOG_PIN("  Reset Pin: ", this->reset_pin_);
#ifdef GT911_BUTTON_COUNT
  for (auto &button : this->buttons_) {
    LOG_BINARY_SENSOR("  ", "Button", button.sensor);
    ESP_LOGCONFIG(TAG, "    Index: %u", button.index);
  }
#endif
}

}  // namespace esphome::gt911
