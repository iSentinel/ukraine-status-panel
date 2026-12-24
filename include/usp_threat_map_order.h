#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <string>

/** Decide which threats get the limited number of markers on the map. */
namespace usp_threat_map_order {

/** Positions of the stored threats in the order they should be drawn. */
template<size_t CAPACITY>
struct Order {
  std::array<uint8_t, CAPACITY> index{};
  size_t count{0};
};

/**
 * Put threats of the watched region first.
 *
 * Inside both groups the received order stays the same: newest first.
 */
template<class Point, size_t CAPACITY, class InWatchedRegion>
Order<CAPACITY> watched_first(const std::array<Point, CAPACITY> &points,
                              size_t count, InWatchedRegion in_watched_region) {
  static_assert(CAPACITY <= UINT8_MAX, "Positions are stored in one byte");
  Order<CAPACITY> order;
  order.count = std::min(count, CAPACITY);
  for (size_t position = 0; position < order.count; ++position)
    order.index[position] = static_cast<uint8_t>(position);
  // Ask about every point once: the region lookup reads the map masks.
  std::array<bool, CAPACITY> watched{};
  for (size_t position = 0; position < order.count; ++position)
    watched[position] = in_watched_region(points[position]);
  std::sort(order.index.begin(), order.index.begin() + order.count,
            [&watched](uint8_t left, uint8_t right) {
              if (watched[left] != watched[right]) return watched[left];
              return left < right;
            });
  return order;
}

/** Tell the user that the map has no room for some of the threats. */
inline std::string hidden_note(unsigned count, uint8_t language) {
  if (count == 0) return {};
  const std::string number = std::to_string(count);
  if (language == 0) return " · ще " + number + " не на мапі";
  if (language == 1) return " · ещё " + number + " не на карте";
  return " · " + number + " more not on map";
}

}  // namespace usp_threat_map_order
