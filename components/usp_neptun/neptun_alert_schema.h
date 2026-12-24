#pragma once

#include "neptun_json_string.h"

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace esphome::usp_neptun {

/** A bounded streaming JSON grammar and regional-alert schema guard. */
class AlertJsonGuard {
 public:
  void feed(char c) {
    if (failed_) return;
    if (quoted_) { string_char_(c); return; }
    if (number_ != Number::NONE && number_char_(c)) return;
    if (failed_) return;
    if (literal_ != nullptr) { literal_char_(c); return; }
    if (c == ' ' || c == '\t' || c == '\n' || c == '\r') return;
    if (finished_) { failed_ = true; return; }
    if (c == '"') { begin_string_(); return; }
    if (c == '{' || c == '[') { open_(c); return; }
    if (c == '}' || c == ']') { close_(c); return; }
    if (c == ':') { colon_(); return; }
    if (c == ',') { comma_(); return; }
    if (c == 't' || c == 'f' || c == 'n') { begin_literal_(c); return; }
    if (c == '-' || (c >= '0' && c <= '9')) { begin_number_(c); return; }
    failed_ = true;
  }

  bool complete() const {
    return !failed_ && finished_ && seen_arrays_ == 3 && depth_ == 0 &&
           !quoted_ && literal_ == nullptr && number_ == Number::NONE;
  }

 private:
  enum class Role : uint8_t { ROOT, OBJECT, ARRAY, ALERT_ARRAY, ALERT_ITEM };
  enum class Next : uint8_t {
    FIRST_KEY, KEY, COLON, VALUE, OBJECT_END,
    FIRST_ITEM, ITEM, ARRAY_END
  };
  enum class Type : uint8_t { OBJECT, ARRAY, STRING, SCALAR };
  enum class Number : uint8_t {
    NONE, SIGN, ZERO, INTEGER, DOT, FRACTION, EXPONENT, EXP_SIGN, EXP_DIGITS
  };
  struct Frame {
    Role role{Role::OBJECT};
    Next next{Next::FIRST_KEY};
    char key[20]{};
    bool level{false};
    bool name{false};
    bool oblast{false};
  };
  static constexpr size_t MAX_DEPTH = 16;
  Frame frames_[MAX_DEPTH]{};
  size_t depth_{0};
  uint8_t seen_arrays_{0};
  bool failed_{false}, started_{false}, finished_{false};
  bool quoted_{false}, string_key_{false}, string_nonempty_{false};
  bool key_overflow_{false};
  char key_buffer_[20]{};
  size_t key_len_{0};
  JsonStringDecoder decoder_{};
  const char *literal_{nullptr};
  size_t literal_pos_{0};
  Number number_{Number::NONE};

  bool equal_(const char *a, const char *b) const {
    return std::strcmp(a, b) == 0;
  }

  bool object_(const Frame &frame) const {
    return frame.role == Role::ROOT || frame.role == Role::OBJECT ||
           frame.role == Role::ALERT_ITEM;
  }

  uint8_t array_key_(const Frame &frame) const {
    if (frame.role != Role::ROOT) return 0;
    if (equal_(frame.key, "raions")) return 1;
    if (equal_(frame.key, "oblasts")) return 2;
    return 0;
  }

  bool begin_value_(Type type) {
    if (depth_ == 0) {
      if (started_ || type != Type::OBJECT) return false;
      started_ = true;
      return true;
    }
    Frame &parent = frames_[depth_ - 1];
    if (parent.next != Next::VALUE && parent.next != Next::FIRST_ITEM &&
        parent.next != Next::ITEM) return false;
    if (parent.role == Role::ALERT_ARRAY && type != Type::OBJECT) return false;
    const uint8_t key = array_key_(parent);
    if (key) {
      if (type != Type::ARRAY || (seen_arrays_ & key)) return false;
      seen_arrays_ |= key;
    }
    if (parent.role == Role::ALERT_ITEM && type != Type::STRING &&
        (equal_(parent.key, "level") || equal_(parent.key, "name") ||
         equal_(parent.key, "oblast"))) return false;
    parent.next = object_(parent) ? Next::OBJECT_END : Next::ARRAY_END;
    return true;
  }

  void open_(char c) {
    const Type type = c == '{' ? Type::OBJECT : Type::ARRAY;
    if (depth_ >= MAX_DEPTH || !begin_value_(type)) { failed_ = true; return; }
    Role role = c == '{' ? Role::OBJECT : Role::ARRAY;
    if (depth_ == 0) role = Role::ROOT;
    else {
      const Frame &parent = frames_[depth_ - 1];
      if (parent.role == Role::ALERT_ARRAY) role = Role::ALERT_ITEM;
      else if (array_key_(parent) != 0) role = Role::ALERT_ARRAY;
    }
    frames_[depth_++] = Frame{};
    Frame &frame = frames_[depth_ - 1];
    frame.role = role;
    frame.next = c == '{' ? Next::FIRST_KEY : Next::FIRST_ITEM;
  }

  void close_(char c) {
    if (depth_ == 0) { failed_ = true; return; }
    const Frame &frame = frames_[depth_ - 1];
    const bool valid = c == '}' ?
        (object_(frame) &&
         (frame.next == Next::FIRST_KEY || frame.next == Next::OBJECT_END)) :
        (!object_(frame) &&
         (frame.next == Next::FIRST_ITEM || frame.next == Next::ARRAY_END));
    if (!valid || (frame.role == Role::ALERT_ITEM &&
                   (!frame.level || (!frame.name && !frame.oblast)))) {
      failed_ = true; return;
    }
    --depth_;
    if (depth_ == 0) finished_ = true;
  }

  void colon_() {
    if (depth_ == 0 || frames_[depth_ - 1].next != Next::COLON) {
      failed_ = true; return;
    }
    frames_[depth_ - 1].next = Next::VALUE;
  }

  void comma_() {
    if (depth_ == 0) { failed_ = true; return; }
    Frame &frame = frames_[depth_ - 1];
    if (object_(frame) && frame.next == Next::OBJECT_END)
      frame.next = Next::KEY;
    else if (!object_(frame) && frame.next == Next::ARRAY_END)
      frame.next = Next::ITEM;
    else failed_ = true;
  }

  void begin_string_() {
    string_key_ = false;
    if (depth_ > 0 && object_(frames_[depth_ - 1])) {
      const Next next = frames_[depth_ - 1].next;
      string_key_ = next == Next::FIRST_KEY || next == Next::KEY;
    }
    if (!string_key_ && !begin_value_(Type::STRING)) {
      failed_ = true; return;
    }
    decoder_.reset();
    key_len_ = 0;
    key_buffer_[0] = '\0';
    key_overflow_ = false;
    string_nonempty_ = false;
    quoted_ = true;
  }

  void finish_string_() {
    if (depth_ == 0) { failed_ = true; return; }
    Frame &frame = frames_[depth_ - 1];
    if (string_key_) {
      if (key_overflow_) frame.key[0] = '\0';
      else {
        std::memcpy(frame.key, key_buffer_, key_len_);
        frame.key[key_len_] = '\0';
      }
      frame.next = Next::COLON;
    } else if (frame.role == Role::ALERT_ITEM) {
      bool *field = nullptr;
      if (equal_(frame.key, "level")) field = &frame.level;
      else if (equal_(frame.key, "name")) field = &frame.name;
      else if (equal_(frame.key, "oblast")) field = &frame.oblast;
      if (field != nullptr) {
        if (*field || !string_nonempty_) failed_ = true;
        *field = true;
      }
    }
  }

  void string_char_(char c) {
    const auto result = decoder_.consume(c);
    if (result.kind == JsonStringDecoder::ERROR) {
      failed_ = true; return;
    }
    if (result.kind == JsonStringDecoder::END) {
      quoted_ = false; finish_string_(); return;
    }
    if (result.kind == JsonStringDecoder::MORE) return;
    string_nonempty_ = true;
    if (string_key_ && !key_overflow_ &&
        !append_json_character(result, key_buffer_, sizeof(key_buffer_), key_len_))
      key_overflow_ = true;
  }

  void begin_literal_(char c) {
    if (!begin_value_(Type::SCALAR)) { failed_ = true; return; }
    literal_ = c == 't' ? "true" : c == 'f' ? "false" : "null";
    literal_pos_ = 1;
  }

  void literal_char_(char c) {
    if (c != literal_[literal_pos_++]) { failed_ = true; return; }
    if (literal_[literal_pos_] == '\0') literal_ = nullptr;
  }

  void begin_number_(char c) {
    if (!begin_value_(Type::SCALAR)) { failed_ = true; return; }
    number_ = c == '-' ? Number::SIGN : c == '0' ?
        Number::ZERO : Number::INTEGER;
  }

  bool number_char_(char c) {
    if (number_ == Number::SIGN && c >= '0' && c <= '9') {
      number_ = c == '0' ? Number::ZERO : Number::INTEGER; return true;
    }
    if (number_ == Number::INTEGER && c >= '0' && c <= '9') return true;
    if ((number_ == Number::DOT || number_ == Number::FRACTION) &&
        c >= '0' && c <= '9') { number_ = Number::FRACTION; return true; }
    if ((number_ == Number::EXPONENT || number_ == Number::EXP_SIGN ||
         number_ == Number::EXP_DIGITS) && c >= '0' && c <= '9') {
      number_ = Number::EXP_DIGITS; return true;
    }
    if ((number_ == Number::ZERO || number_ == Number::INTEGER) && c == '.') {
      number_ = Number::DOT; return true;
    }
    if ((number_ == Number::ZERO || number_ == Number::INTEGER ||
         number_ == Number::FRACTION) && (c == 'e' || c == 'E')) {
      number_ = Number::EXPONENT; return true;
    }
    if (number_ == Number::EXPONENT && (c == '+' || c == '-')) {
      number_ = Number::EXP_SIGN; return true;
    }
    const bool ended = number_ == Number::ZERO || number_ == Number::INTEGER ||
                       number_ == Number::FRACTION || number_ == Number::EXP_DIGITS;
    if (!ended || !(c == ',' || c == '}' || c == ']' ||
                    c == ' ' || c == '\t' || c == '\n' || c == '\r')) {
      failed_ = true; return true;
    }
    number_ = Number::NONE;
    return false;
  }
};

}  // namespace esphome::usp_neptun

