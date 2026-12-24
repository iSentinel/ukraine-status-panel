#include "optional_sht4x.h"
#include "esphome/core/hal.h"

#include <cassert>
#include <cmath>
#include <cstdio>

using esphome::fake_now_ms;
using esphome::sensor::Sensor;
using esphome::sensirion_common::bus;
using esphome::usp_optional_sht4x::OptionalSHT4XComponent;

static void absence_then_hotplug(OptionalSHT4XComponent &component,
                                  Sensor &temp, Sensor &humidity) {
  component.setup();
  assert(!component.detected() && component.warning().empty());
  component.update();
  assert(bus.probes == 1 && temp.publishes == 0);
  fake_now_ms = 299999;
  bus.online = true;
  component.update();
  assert(bus.probes == 1 && !component.detected());
  fake_now_ms = 300000;
  component.update();
  assert(bus.probes == 2 && component.detected());
  assert(component.serial_number() == 0x12345678);
  assert(component.last_read_ok());
  assert(temp.publishes == 1 && humidity.publishes == 1);
  assert(std::isfinite(temp.state) && std::isfinite(humidity.state));
}

static void crc_disconnect(OptionalSHT4XComponent &component,
                           Sensor &temp, Sensor &humidity) {
  auto first = component.last_good_reading();
  assert(first && first->measured_ms == fake_now_ms);
  bus.measure_crc_bad = true;
  component.update();
  component.update();
  assert(component.detected() && !component.last_read_ok());
  assert(component.warning() == "SHT4x communication retry");
  component.update();
  assert(!component.detected() && component.serial_number() == 0);
  assert(component.warning() == "SHT4x disconnected");
  assert(std::isnan(temp.state) && std::isnan(humidity.state));
  assert(temp.publishes == 2 && humidity.publishes == 2);
  assert(component.last_good_reading()->measured_ms == first->measured_ms);
}

static void bad_serial_then_recover(OptionalSHT4XComponent &component,
                                     Sensor &temp, Sensor &humidity) {
  bus.serial_crc_bad = true;
  bus.measure_crc_bad = false;
  fake_now_ms += 59999;
  component.update();
  assert(!component.detected());
  fake_now_ms += 1;
  component.update();
  assert(!component.detected());
  assert(component.warning() == "SHT4x probe CRC fault");
  assert(temp.publishes == 2);
  bus.serial_crc_bad = false;
  fake_now_ms += 60000;
  bus.raw_humidity = 65535;
  component.update();
  assert(component.detected() && component.last_read_ok());
  assert(component.warning().empty());
  assert(humidity.state == 100.0f);
  assert(temp.publishes == 3 && humidity.publishes == 3);
}

int main() {
  OptionalSHT4XComponent component;
  Sensor temp;
  Sensor humidity;
  component.set_temperature_sensor(&temp);
  component.set_humidity_sensor(&humidity);
  absence_then_hotplug(component, temp, humidity);
  crc_disconnect(component, temp, humidity);
  bad_serial_then_recover(component, temp, humidity);
  std::puts("R43315_REAL_SHT4X_COMPONENT=PASS "
            "quiet_absence hotplug crc_failure unavailable "
            "last_good_preserved probe_crc_recovery humidity_clamped");
}
