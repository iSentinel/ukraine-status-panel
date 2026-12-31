#pragma once
// Which service gives the official alerts, and how two of them are joined.
//
// Regions: siren.pp.ua first, NEPTUN when it does not answer. The city of
// Kyiv: Kyiv Digital, joined with the list of the regions. A service that is
// silent, or one that is a little behind, must never look like an all-clear.
//
// Plain C++: tested on a computer (tests/alert-sources-native.cpp).
#include "neptun_alert_parser.h"

#include <algorithm>
#include <array>
#include <cstdint>

namespace esphome::usp_neptun {

/// The service that gave the list of the regions.
/// KYIV: no list at all, only the city of Kyiv is known.
enum class ListServer : uint8_t { NONE = 0, SIREN = 1, NEPTUN = 2, KYIV = 3 };

/// How one request ended.
enum class FetchEnd : uint8_t { OK, FAILED, BUSY };

/// Name for the log and the status page.
constexpr const char *server_name(ListServer server) {
  return server == ListServer::SIREN ? "siren.pp.ua"
       : server == ListServer::NEPTUN ? "NEPTUN"
       : server == ListServer::KYIV ? "Kyiv Digital" : "none";
}

/// Gives siren.pp.ua a rest of two minutes after a failed request.
class SirenRest {
 public:
  static constexpr uint32_t REST_MS = 120000;

  void failed(uint32_t now) {
    this->resting_ = true;
    this->since_ = now;
  }
  bool ready(uint32_t now) {
    if (this->resting_ && now - this->since_ >= REST_MS) this->resting_ = false;
    return !this->resting_;
  }

 private:
  bool resting_{false};
  uint32_t since_{0};
};

using RegionLevels = std::array<uint8_t, REGION_ALERT_COUNT>;

/// Keeps known alerts for a minute after the list comes from another service:
/// that one may simply learn of the same alert a little later. After a longer
/// break the known alerts are too old to be shown again.
class ServerChange {
 public:
  static constexpr uint32_t HOLD_MS = 60000;
  static constexpr uint32_t OLD_MS = 120000;

  /// Call with every good list. Raises `levels` while the hold lasts.
  void apply(ListServer server, RegionLevels &levels, uint32_t &whole,
             uint32_t now) {
    if (server != this->server_) {
      this->holding_ = this->server_ != ListServer::NONE &&
                       now - this->shown_ms_ < OLD_MS;
      this->since_ = now;
      this->held_ = this->shown_;
      this->held_whole_ = this->shown_whole_;
      this->server_ = server;
    }
    if (this->holding_ && now - this->since_ >= HOLD_MS) this->holding_ = false;
    if (this->holding_) this->raise_(levels, whole);
    this->shown_ms_ = now;
    this->shown_ = levels;
    this->shown_whole_ = whole;
  }

  ListServer server() const { return this->server_; }

 private:
  void raise_(RegionLevels &levels, uint32_t &whole) const {
    for (size_t index = 0; index < levels.size(); ++index) {
      if (this->held_[index] <= levels[index]) continue;
      levels[index] = this->held_[index];
      whole |= this->held_whole_ & (1UL << index);
    }
  }

  ListServer server_{ListServer::NONE};
  bool holding_{false};
  uint32_t since_{0};
  uint32_t shown_ms_{0};  // Time of the last good list.
  RegionLevels held_{}, shown_{};
  uint32_t held_whole_{0}, shown_whole_{0};
};

/// Joins Kyiv Digital with the list of the regions for the city of Kyiv.
class KyivCity {
 public:
  static constexpr int NO_ANSWER = -1;
  static constexpr uint8_t CLEAR_LISTS = 3;
  static constexpr uint32_t CLEAR_MS = 60000;

  /**
   * Level to show: 0 none, 1 yellow, 2 red, or NO_ANSWER when nobody knows.
   *
   * An alert of either service counts. When Kyiv Digital reported an alert
   * and is silent now, the alert ends only after three good lists without
   * Kyiv, over at least a minute.
   *
   * @param direct answer of Kyiv Digital, NO_ANSWER when there is none
   * @param list   level of Kyiv in the list, NO_ANSWER without a good list
   */
  int join(int direct, int list, uint32_t now) {
    if (direct != NO_ANSWER) {
      this->last_ = direct;
      this->clear_lists_ = 0;
      return std::max(direct, list);
    }
    if (this->last_ <= 0) return list;
    if (list != 0) {
      this->clear_lists_ = 0;
      return std::max(this->last_, list);
    }
    if (this->clear_lists_ == 0) this->clear_since_ = now;
    if (this->clear_lists_ < CLEAR_LISTS) ++this->clear_lists_;
    if (this->clear_lists_ < CLEAR_LISTS || now - this->clear_since_ < CLEAR_MS)
      return this->last_;
    this->last_ = 0;
    return 0;
  }

  /// Forget everything: the panel watches another region.
  void reset() { *this = KyivCity{}; }

 private:
  int last_{NO_ANSWER};
  uint8_t clear_lists_{0};
  uint32_t clear_since_{0};
};

}  // namespace esphome::usp_neptun
