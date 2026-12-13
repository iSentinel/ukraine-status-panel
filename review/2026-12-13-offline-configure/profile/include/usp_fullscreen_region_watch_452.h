#pragma once

#if __has_include("esphome/components/usp_neptun/neptun_threat_point.h")
#include "esphome/components/usp_neptun/neptun_threat_point.h"
#else
#include "neptun_threat_point.h"
#endif

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

namespace usp_fullscreen_region_watch {

using esphome::usp_neptun::ThreatPoint;
using esphome::usp_neptun::THREAT_POINT_CAPACITY;

/** Only published coordinates are compared, never predicted positions. */
struct Observation {
  uint32_t id{0};
  uint32_t epoch{0};
  uint16_t region{0};
  int16_t x{0};
  int16_t y{0};
};

struct Report {
  bool available{false};
  uint16_t region{0};
  uint16_t objects{0};
  uint16_t new_objects{0};
  uint16_t entered{0};
  uint16_t moved{0};
  uint16_t left{0};
  uint16_t missing{0};
  uint32_t sequence{0};
};

/** Track stable Neptun IDs between accepted source generations. */
class Tracker {
 public:
  template<class Locator>
  Report update(const ThreatPoint *points, size_t count, uint32_t sequence,
                uint16_t selected_region, bool available, Locator locate) {
    if (!available || points == nullptr || sequence == 0U) {
      this->reset();
      last_.region = selected_region;
      return last_;
    }
    if (has_previous_ && sequence < sequence_)
      this->reset();  // A rolled-back source generation starts a baseline.
    if (has_previous_ && sequence == sequence_ &&
        last_.region == selected_region && last_.available) return last_;
    Report next{};
    next.available = true;
    next.region = selected_region;
    next.sequence = sequence;
    std::array<Observation, THREAT_POINT_CAPACITY> observations{};
    const size_t size = std::min(count, THREAT_POINT_CAPACITY);
    for (size_t index = 0; index < size; ++index)
      observations[index] = make_observation_(points[index], locate);
    tally_current_(next, observations, size, selected_region);
    if (has_previous_ && selected_region == last_.region)
      tally_previous_(next, observations, size, selected_region);
    if (!has_previous_ || sequence != sequence_) {
      previous_ = observations;
      previous_count_ = size;
      sequence_ = sequence;
      has_previous_ = true;
    }
    last_ = next;
    return last_;
  }

  void reset() { *this = Tracker{}; }

 private:
  template<class Locator>
  static Observation make_observation_(const ThreatPoint &point, Locator locate) {
    Observation result;
    result.id = point.id_hash;
    result.epoch = point.updated_epoch;
    if (!std::isfinite(point.longitude) || !std::isfinite(point.latitude))
      return result;
    result.region = locate(point);
    result.x = static_cast<int16_t>(point.longitude * 100.0f);
    result.y = static_cast<int16_t>(point.latitude * 100.0f);
    return result;
  }

  static bool ambiguous_(const std::array<Observation, THREAT_POINT_CAPACITY> &items,
                         size_t count, uint32_t id) {
    if (id == 0U) return true;
    bool seen = false;
    for (size_t index = 0; index < count; ++index) {
      if (items[index].id != id) continue;
      if (seen) return true;
      seen = true;
    }
    return false;
  }

  const Observation *find_previous_(uint32_t id) const {
    if (id == 0) return nullptr;
    for (size_t index = 0; index < previous_count_; ++index)
      if (previous_[index].id == id) return &previous_[index];
    return nullptr;
  }

  void tally_current_(Report &report,
                      const std::array<Observation, THREAT_POINT_CAPACITY> &current,
                      size_t count, uint16_t selected) const {
    for (size_t index = 0; index < count; ++index) {
      const auto &point = current[index];
      if (point.region != selected) continue;
      ++report.objects;
      if (!has_previous_ || report.region != last_.region || point.id == 0 ||
          ambiguous_(current, count, point.id) ||
          ambiguous_(previous_, previous_count_, point.id))
        continue;  // Ambiguous ID: count reports, not fictional motion.
      const auto *old = find_previous_(point.id);
      if (old == nullptr) { ++report.new_objects; continue; }
      if (old->region != selected) { ++report.entered; continue; }
      const int dx = static_cast<int>(point.x) - old->x;
      const int dy = static_cast<int>(point.y) - old->y;
      if (point.epoch > old->epoch && dx * dx + dy * dy >= 16)
        ++report.moved;
    }
  }

  void tally_previous_(Report &report,
                       const std::array<Observation, THREAT_POINT_CAPACITY> &current,
                       size_t count, uint16_t selected) const {
    for (size_t index = 0; index < previous_count_; ++index) {
      const auto &old = previous_[index];
      if (old.region != selected || old.id == 0 ||
          ambiguous_(previous_, previous_count_, old.id) ||
          ambiguous_(current, count, old.id)) continue;
      const Observation *now = nullptr;
      for (size_t next = 0; next < count; ++next)
        if (current[next].id == old.id) { now = &current[next]; break; }
      if (now == nullptr) ++report.missing;
      else if (now->region != selected) ++report.left;
    }
  }

  std::array<Observation, THREAT_POINT_CAPACITY> previous_{};
  size_t previous_count_{0};
  uint32_t sequence_{0};
  bool has_previous_{false};
  Report last_{};
};

/** Keep the watched region legible in all three UI languages. */
inline std::string summary(const Report &report, const char *region_name,
                           uint8_t language) {
  const char *name = region_name == nullptr ? "--" : region_name;
  char result[224];
  const uint8_t lang = language <= 2 ? language : 2;
  if (!report.available) {
    static constexpr const char *formats[] = {
        "Стежимо: %s · немає свіжих даних",
        "Слежение: %s · нет свежих данных",
        "Watching: %s · no fresh data",
    };
    std::snprintf(result, sizeof(result), formats[lang], name);
  } else {
    static constexpr const char *formats[] = {
        "Стежимо: %s · об'єктів %u · нових %u · рух %u · вийшли %u · зникли %u",
        "Слежение: %s · объектов %u · новых %u · движение %u · вышли %u · пропали %u",
        "Watching: %s · objects %u · new %u · moved %u · left %u · missing %u",
    };
    std::snprintf(result, sizeof(result), formats[lang], name,
                  report.objects, report.new_objects + report.entered,
                  report.moved, report.left, report.missing);
  }
  return result;
}

}  // namespace usp_fullscreen_region_watch
