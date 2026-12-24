#pragma once
#include <cstddef>
#include <cstdint>

namespace esphome::i2c {
enum ErrorCode {
  ERROR_OK = 0,
  ERROR_NOT_ACKNOWLEDGED = 1,
  ERROR_BUS = 2
};
}  // namespace esphome::i2c

namespace esphome::sensirion_common {
constexpr uint8_t CRC_POLYNOMIAL = 0x31;

inline uint8_t crc8(const uint8_t *data, size_t length, uint8_t init,
                    uint8_t polynomial, bool) {
  auto crc = init;
  for (size_t i = 0; i < length; ++i) {
    crc ^= data[i];
    for (unsigned bit = 0; bit < 8; ++bit)
      crc = (crc & 0x80) ? uint8_t((crc << 1) ^ polynomial)
                         : uint8_t(crc << 1);
  }
  return crc;
}

struct BusFixture {
  bool online{false};
  bool serial_crc_bad{false};
  bool probe_bus_error{false};
  bool measure_write_fail{false};
  bool measure_crc_bad{false};
  uint16_t raw_temp{32768};
  uint16_t raw_humidity{32768};
  unsigned probes{0};
  unsigned measures{0};
};

inline BusFixture bus{};

class SensirionI2CDevice {
 public:
  i2c::ErrorCode write(const uint8_t *data, size_t size) {
    if (size != 1 || data[0] != 0x89) return i2c::ERROR_BUS;
    ++bus.probes;
    if (!bus.online) return i2c::ERROR_NOT_ACKNOWLEDGED;
    return bus.probe_bus_error ? i2c::ERROR_BUS : i2c::ERROR_OK;
  }

  i2c::ErrorCode read(uint8_t *data, size_t size) {
    if (!bus.online || size != 6) return i2c::ERROR_BUS;
    data[0] = 0x12;
    data[1] = 0x34;
    data[2] = crc8(data, 2, 0xFF, CRC_POLYNOMIAL, true);
    data[3] = 0x56;
    data[4] = 0x78;
    data[5] = crc8(data + 3, 2, 0xFF, CRC_POLYNOMIAL, true);
    if (bus.serial_crc_bad) data[5] ^= 0x01;
    return i2c::ERROR_OK;
  }

  bool write_command(uint8_t command) {
    if (command != 0xFD) return false;
    return bus.online && !bus.measure_write_fail;
  }

  bool read_data(uint16_t *words, size_t count) {
    ++bus.measures;
    if (!bus.online || bus.measure_crc_bad || count != 2) return false;
    words[0] = bus.raw_temp;
    words[1] = bus.raw_humidity;
    return true;
  }

 protected:
  uint8_t address_{0x44};
};

}  // namespace esphome::sensirion_common

namespace esphome {
using sensirion_common::crc8;
}
