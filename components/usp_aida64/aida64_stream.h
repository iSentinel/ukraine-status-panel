#pragma once
// Reads the answer of AIDA64 RemoteSensor (a "text/event-stream").
//
// Taken from USP Mini (src/MiniAida64Stream.h). One byte goes in at a time,
// so an answer of any size needs only one line of memory. A damaged line
// drops the whole event: half of the readings are never shown as all.
//
// Plain C++: tested on a computer (tests/aida64-native.cpp).

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace esphome::usp_aida64 {

// Values in hundredths of the displayed unit; validity is per complete event.
// Places of the readings: 0 CPU load, 1 CPU temperature, 2 CPU power,
// 3 memory load, 4 drive temperature, 5 download, 6 upload, 7 FPS,
// 8 GPU load, 9 GPU temperature. Bit `i` of `valid` belongs to place `i`.
constexpr unsigned kAidaReadings = 10;
constexpr unsigned kAidaFps = 7, kAidaGpuLoad = 8, kAidaGpuTemp = 9;
struct Aida64Sample {
  int32_t values[kAidaReadings]{};
  uint16_t valid = 0;
};

class Aida64Stream {
 public:
  explicit Aida64Stream(bool requireHttp = false) : requireHttp_(requireHttp) { reset(); }
  bool takeReload() { const bool value = reload_; reload_ = false; return value; }

  void reset() {
    used_ = seen_ = 0;
    lineState_ = 0;
    reload_ = false;
    clearPending();
    httpOk_ = contentOk_ = false;
  }

  // Keep only one field, not the entire SSE event.
  bool feed(char c, Aida64Sample& out) {
    if (c == '\n') return finish(out);
    if ((lineState_ & (kCr | kInvalid)) || !c) { lineState_ = kInvalid; return false; }
    if (c == '\r') { lineState_ |= kCr; return false; }
    if (used_ == sizeof(line_) - 1) { lineState_ = kInvalid; return false; }
    line_[used_++] = c;
    if (!lineState_ && used_ == 6 && !memcmp(line_, "data: ", 6)) {
      if (requireHttp_ && (!httpOk_ || !contentOk_)) { lineState_ = kInvalid; return false; }
      lineState_ = kData;
      clearPending();
      seen_ = used_ = 0;
    }
    if (lineState_ == kData && c == '}' && used_ >= 3 && !memcmp(line_ + used_ - 3, "{|}", 3)) {
      line_[used_ - 3] = 0;
      if (!parseField(line_, pending_, seen_)) lineState_ = kInvalid;
      used_ = 0;
    }
    return false;
  }

 private:
  static bool starts_with(const char* text, const char* start) {
    return !strncmp(text, start, strlen(start));
  }

  // Invalid slots remain zero; an empty sample needs no further clearing.
  void clearPending() { if (pending_.valid) pending_ = {}; }

  bool finish(Aida64Sample& out) {
    bool ready = false;
    if (lineState_ & kInvalid) clearPending();
    else if (lineState_ & kData) {
      line_[used_] = 0;
      if (!seen_ && !strcmp(line_, "ReLoad")) reload_ = true;
      if (used_) clearPending();
    } else if (!used_) {
      if (pending_.valid) { out = pending_; ready = true; }
      clearPending();
    } else {
      line_[used_] = 0;
      if (starts_with(line_, "HTTP/")) {
        const char* status = strchr(line_, ' ');
        httpOk_ = status && !strncmp(status, " 200", 4) &&
            (status[4] == ' ' || !status[4]);
        contentOk_ = false;
      } else if (starts_with(line_, "Content-Type: text/event-stream")) {
        contentOk_ = !line_[31] || line_[31] == ';';
      }
      clearPending();
    }
    used_ = seen_ = 0;
    lineState_ = 0;
    return ready;
  }

  // AIDA64 writes temperatures as "48\u00b0C". A profile kept in plain
  // ASCII writes " C" instead, so both spellings are read: an optional
  // space and an optional degree sign before the letter.
  static const char* skipDegree(const char* p) {
    if (*p == ' ') ++p;
    if (p[0] == '\xc2' && p[1] == '\xb0') p += 2;
    return p;
  }

  static bool number(const char* p, const char* unit, int32_t& out,
                     bool temperature = false) {
    bool negative = *p == '-';
    if (negative) ++p;
    unsigned digit = *p - '0';
    if (digit > 9) return false;
    int32_t n = 0;
    do {
      if (n > 1000000) return false;
      n = n * 10 + int32_t(digit);
      digit = *++p - '0';
    } while (digit <= 9);
    n *= 100;
    if (*p == '.') {
      digit = *++p - '0';
      if (digit > 9) return false;
      n += 10 * int32_t(digit);
      digit = *++p - '0';
      if (digit <= 9) {
        n += int32_t(digit);
        ++p;
      }
    }
    if (temperature) p = skipDegree(p);
    // No sensor unit starts with a digit, so this also rejects extra decimals.
    if (strcmp(p, unit)) return false;
    out = negative ? -n : n;
    return true;
  }

  // What a reading measures; it decides the unit and the allowed range.
  enum Kind : uint8_t { kPercent, kTemperature, kWatt, kRate, kFrames };
  static Kind kindOf(unsigned i) {
    return i == 0 || i == 3 || i == kAidaGpuLoad ? kPercent :
           i == 1 || i == 4 || i == kAidaGpuTemp ? kTemperature :
           i == 2 ? kWatt : i == kAidaFps ? kFrames : kRate;
  }

  // Read the value after a known label into `n` (hundredths); false when
  // the text is not a number with the unit of `kind` inside its range.
  static bool valueOf(const char* text, Kind kind, int32_t& n) {
    const char* unit = kind == kPercent ? "%" : kind == kTemperature ? "C" :
        kind == kWatt ? " W" : kind == kFrames ? " FPS" : " KB/s";
    if (!number(text, unit, n, kind == kTemperature)) return false;
    if (kind == kPercent) return n >= 0 && n <= 10000;
    if (kind == kFrames) return n >= 0 && n <= 1000000;
    return kind == kTemperature || n >= 0;
  }

  static bool parseField(char* p, Aida64Sample& out, uint8_t& seen) {
    // The space ends the label and starts the value.
    static constexpr char keys[][11] = {
        "CPU_LOAD ", "CPU_TEMP ", "CPU_POWER ", "RAM_LOAD ",
        "SSD_TEMP ", "NET_RX ", "NET_TX ", "FPS ", "GPU_LOAD ", "GPU_TEMP "};

    static_assert(sizeof(keys) / sizeof(keys[0]) == kAidaReadings, "one label per validity bit");
    char* value = strchr(p, '|');
    if (value) {
      ++value;
      // Both sources share the same optional FPS slot.
      if ((value[0] == 'A' && starts_with(value, "AIDA FPS ")) ||
          (value[0] == 'R' && starts_with(value, "RTSS FPS ")))
        value += 5;
      const char* space = strchr(value, ' ');
      if (!space) return true;
      const size_t len = space + 1 - value;
      if (len >= sizeof(keys[0])) return true;
      for (uint8_t i = 0; i < kAidaReadings; ++i) {
        if (strncmp(value, keys[i], len)) continue;
        const uint16_t bit = uint16_t(1u << i);
        seen = 1;  // The line holds a known label, so it is not "ReLoad".
        int32_t n;
        if (valueOf(value + len, kindOf(i), n)) {
          // One reading may be sent by several sensors (the ready profile
          // names the CPU and its package, and every network adapter, since
          // a PC has only some of them): the largest value is shown.
          if (!(out.valid & bit) || n > out.values[i]) out.values[i] = n;
          out.valid |= bit;
        }
        break;  // Sensor keys are mutually exclusive.
      }
    }
    return true;
  }

  // Only written bytes are inspected; finish() terminates the string.
  char line_[96];
  Aida64Sample pending_{};
  uint8_t used_ = 0, seen_ = 0;
  // A CR is valid only immediately before LF. Reject the rest of a bad line.
  enum : uint8_t { kData = 1, kCr = 2, kInvalid = 4 };
  uint8_t lineState_;
  bool reload_ : 1;
  bool requireHttp_ : 1;
  bool httpOk_ : 1;
  bool contentOk_ : 1;
};

}  // namespace esphome::usp_aida64

