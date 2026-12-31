#pragma once
// Finds the packed data inside a gzip answer (RFC 1952).
// Plain C++: tests/alert-sources-native.cpp.
#include <cstddef>
#include <cstdint>

namespace esphome::usp_neptun {

struct GzipFrame {
  bool valid{false};
  const uint8_t *packed{nullptr};  // Raw deflate data.
  size_t packed_size{0};
  uint32_t crc{0};                 // CRC-32 of the unpacked text.
  uint32_t size{0};                // Length of the unpacked text.
};

inline uint32_t gzip_number(const uint8_t *data) {
  return static_cast<uint32_t>(data[0]) | static_cast<uint32_t>(data[1]) << 8 |
         static_cast<uint32_t>(data[2]) << 16 |
         static_cast<uint32_t>(data[3]) << 24;
}

/// Position after a text that ends with a zero byte.
inline size_t gzip_skip_text(const uint8_t *data, size_t size, size_t at) {
  while (at < size && data[at] != 0) ++at;
  return at + 1;
}

/// Check the header and the sizes. The caller checks the CRC after unpacking.
inline GzipFrame gzip_frame(const uint8_t *data, size_t size) {
  constexpr size_t HEADER = 10, TRAILER = 8;
  constexpr uint8_t HEADER_CRC = 2, EXTRA = 4, NAME = 8, COMMENT = 16;
  if (data == nullptr || size < HEADER + TRAILER) return {};
  if (data[0] != 0x1F || data[1] != 0x8B || data[2] != 8) return {};
  const uint8_t flags = data[3];
  if ((flags & 0xE0) != 0) return {};
  size_t at = HEADER;
  if (flags & EXTRA) at += 2U + data[at] + (static_cast<size_t>(data[at + 1]) << 8);
  if (flags & NAME) at = gzip_skip_text(data, size, at);
  if (flags & COMMENT) at = gzip_skip_text(data, size, at);
  if (flags & HEADER_CRC) at += 2;
  if (at + TRAILER >= size) return {};
  const uint8_t *trailer = data + size - TRAILER;
  return {true, data + at, size - at - TRAILER, gzip_number(trailer),
          gzip_number(trailer + 4)};
}

}  // namespace esphome::usp_neptun
