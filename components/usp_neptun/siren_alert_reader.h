#pragma once
// Reads the answers of siren.pp.ua and Kyiv Digital.
//
// siren.pp.ua sends one record for each region, district or community with an
// alert. Only air alerts count, as in the list of NEPTUN.
//
// Plain C++ with ArduinoJson: tests/alert-sources-native.cpp.
#include "neptun_alert_parser.h"
#include "siren_places.h"

#include <ArduinoJson.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <iterator>

namespace esphome::usp_neptun {

/// Region of a numbered place. `whole`: the place is the region itself.
struct SirenPlace {
  uint16_t region{0};
  bool whole{false};
};

/// Region of a community: that of the district with the nearest first number.
inline uint16_t siren_community_region(uint32_t id) {
  if (id > LAST_SIREN_COMMUNITY) return 0;
  const SirenDistrict *found = nullptr;
  for (const auto &district : SIREN_DISTRICTS) {
    if (district.community > id) continue;
    if (found == nullptr || district.community > found->community)
      found = &district;
  }
  return found == nullptr ? 0 : found->region;
}

/// Find the region of a place; region 0 means that the number is unknown.
inline SirenPlace siren_place(uint32_t id) {
  for (const auto &city : SIREN_CITIES)
    if (city.id == id) return {city.region, false};
  if (id >= FIRST_SIREN_DISTRICT &&
      id - FIRST_SIREN_DISTRICT < std::size(SIREN_DISTRICTS))
    return {SIREN_DISTRICTS[id - FIRST_SIREN_DISTRICT].region, false};
  if (id <= UINT16_MAX && region_alert_index(static_cast<uint16_t>(id)) >= 0)
    return {static_cast<uint16_t>(id), true};
  return {siren_community_region(id), false};
}

/// "2026-12-30T04:31:03" of the moment one day ago; "" without a set clock.
struct DayAgo {
  char text[20]{};
  explicit DayAgo(uint32_t now_epoch) {
    if (now_epoch == 0) return;
    const std::time_t moment = static_cast<std::time_t>(now_epoch) - 86400;
    std::tm utc{};
    gmtime_r(&moment, &utc);
    std::strftime(this->text, sizeof(this->text), "%Y-%m-%dT%H:%M:%S", &utc);
  }
  /// True for a well-formed time before that moment.
  bool before(const char *stamp) const {
    int part[6];
    if (this->text[0] == '\0' || stamp == nullptr) return false;
    if (std::sscanf(stamp, "%4d-%2d-%2dT%2d:%2d:%2d", &part[0], &part[1],
                    &part[2], &part[3], &part[4], &part[5]) != 6) return false;
    return std::strncmp(stamp, this->text, sizeof(this->text) - 1) < 0;
  }
};

/// Highest level of one alert. An alert without a known level is red.
inline uint8_t siren_level(JsonArrayConst levels, uint16_t *unknown) {
  uint8_t highest = 0;
  for (JsonObjectConst level : levels) {
    const char *name = level["alertLevel"] | "";
    const bool yellow = std::strcmp(name, "Yellow") == 0;
    if (!yellow && std::strcmp(name, "Red") != 0) ++*unknown;
    highest = std::max<uint8_t>(highest, yellow ? 1 : 2);
  }
  return highest == 0 ? 2 : highest;
}

/// Fields that are kept while reading; the rest of the list is skipped.
inline JsonDocument siren_filter() {
  JsonDocument filter;
  filter[0]["regionId"] = true;
  auto alert = filter[0]["activeAlerts"][0];
  alert["regionId"] = true;
  alert["regionType"] = true;
  alert["type"] = true;
  alert["lastUpdate"] = true;
  alert["activeAlertLevels"][0]["alertLevel"] = true;
  return filter;
}

/// Add one air alert to the result.
inline void count_siren_alert(JsonObjectConst alert, uint32_t id,
                              AlertScanResult *result) {
  ++result->entries;
  const SirenPlace place = siren_place(id);
  const int index = region_alert_index(place.region);
  if (index < 0) {
    ++result->unknown_regions;
    return;
  }
  const uint8_t level = siren_level(
      alert["activeAlertLevels"].as<JsonArrayConst>(), &result->unknown_levels);
  auto &shown = result->levels[static_cast<size_t>(index)];
  shown = std::max(shown, level);
  if (place.whole) result->whole_regions |= 1UL << index;
}

/**
 * Read the whole list. `result` stays unchanged when the list is damaged.
 *
 * Some communities near the front have had an alert for months. After one day
 * the alert of a single community no longer counts for its region; NEPTUN
 * leaves such alerts out as well.
 *
 * @param now_epoch current time, 0 when the clock is not set yet
 */
inline bool read_siren_alerts(JsonVariantConst root, uint32_t now_epoch,
                              AlertScanResult *result) {
  if (!root.is<JsonArrayConst>()) return false;
  AlertScanResult next;
  next.saw_alerts = true;
  const DayAgo day_ago(now_epoch);
  for (JsonVariantConst place : root.as<JsonArrayConst>()) {
    if (!place["regionId"].is<const char *>() ||
        !place["activeAlerts"].is<JsonArrayConst>()) return false;
    for (JsonObjectConst alert : place["activeAlerts"].as<JsonArrayConst>()) {
      if (!alert["type"].is<const char *>()) return false;
      if (std::strcmp(alert["type"], "AIR") != 0) continue;
      const bool community =
          std::strcmp(alert["regionType"] | "", "Community") == 0;
      if (community && day_ago.before(alert["lastUpdate"])) continue;
      const char *id = alert["regionId"] | place["regionId"].as<const char *>();
      count_siren_alert(alert, std::strtoul(id, nullptr, 10), &next);
    }
  }
  *result = next;
  return true;
}

/**
 * Read the answer of Kyiv Digital.
 *
 * It names no level: drones alone are yellow, everything else is red, as in
 * USP Mini.
 *
 * @return 0 no alert, 1 yellow, 2 red, or -1 for an answer that is not clear
 */
inline int read_kyiv_level(JsonVariantConst root) {
  const JsonVariantConst current = root["current"];
  if (!current["state"].is<int>() || !current["causes"].is<JsonArrayConst>())
    return -1;
  const int state = current["state"];
  const auto causes = current["causes"].as<JsonArrayConst>();
  if (state == 0) return causes.size() == 0 ? 0 : -1;
  if (state != 1) return -1;
  bool only_drones = causes.size() != 0;
  for (JsonVariantConst cause : causes) {
    const char *name = cause | "";
    only_drones = only_drones && (std::strcmp(name, "drone") == 0 ||
                                  std::strcmp(name, "massive-drone") == 0);
  }
  return only_drones ? 1 : 2;
}

}  // namespace esphome::usp_neptun
