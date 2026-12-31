#pragma once
// How old an answer is, judged by its own headers.
//
// "Status 200" does not mean "new": a cache between the service and the panel
// can go on giving an old copy. The age of a copy is in the header Age, and
// the difference between Last-Modified and the present time shows it as well.
//
// Plain C++: tested on a computer (tests/alert-sources-native.cpp).
#include "usp_http_retry_after.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace esphome::usp_neptun {

/// Seconds since 1970 for a date such as "Thu, 31 Dec 2026 04:55:00 GMT",
/// 0 when the text is something else.
inline int64_t http_date(const char *text) {
  static constexpr char MONTHS[] = "JanFebMarAprMayJunJulAugSepOctNovDec";
  char month[4] = {}, zone[4] = {};
  int day, year, hour, minute, second;
  if (text == nullptr ||
      std::sscanf(text, "%*3s, %2d %3s %4d %2d:%2d:%2d %3s", &day, month,
                  &year, &hour, &minute, &second, zone) != 7 ||
      std::strcmp(zone, "GMT") != 0 || std::strlen(month) != 3)
    return 0;
  const char *found = std::strstr(MONTHS, month);
  if (found == nullptr || (found - MONTHS) % 3 != 0 || year < 1970 ||
      day < 1 || day > 31 || hour > 23 || minute > 59 || second > 60)
    return 0;
  // Count the years from March, so that the leap day is the last one.
  const int number = static_cast<int>(found - MONTHS) / 3;  // January is 0
  const int from_march = (number + 10) % 12;
  const int64_t y = year - (number < 2 ? 1 : 0);
  const int64_t days = y * 365 + y / 4 - y / 100 + y / 400 +
                       (from_march * 153 + 2) / 5 + day - 1 - 719468;
  return days * 86400 + hour * 3600 + minute * 60 + second;
}

/// Collects the headers of one answer that tell its age.
class AnswerAge {
 public:
  static constexpr int UNKNOWN = -1;

  void header(const char *key, const char *value) {
    using usp_http_retry_after::ascii_iequal;
    if (ascii_iequal(key, "Age")) {
      int seconds = 0;
      if (std::sscanf(value, "%9d", &seconds) == 1 && seconds >= 0)
        this->age_ = seconds;
    }
    if (ascii_iequal(key, "Date")) this->date_ = http_date(value);
    if (ascii_iequal(key, "Last-Modified")) this->modified_ = http_date(value);
  }

  /// The largest age that any header shows, UNKNOWN when none does.
  /// `now` is the clock of the panel in seconds since 1970, 0 when not set.
  int seconds(int64_t now) const {
    int64_t age = this->age_;
    if (this->modified_ != 0) {
      const int64_t present = std::max(now, this->date_);
      if (present != 0)
        age = std::max({age, present - this->modified_, int64_t{0}});
    }
    return static_cast<int>(std::min<int64_t>(age, INT32_MAX));
  }

 private:
  int age_{UNKNOWN};
  int64_t date_{0}, modified_{0};
};

/// True when the headers prove that the answer is not older than `limit`.
constexpr bool fresh_answer(int age, int limit) {
  return age >= 0 && age <= limit;
}

}  // namespace esphome::usp_neptun
