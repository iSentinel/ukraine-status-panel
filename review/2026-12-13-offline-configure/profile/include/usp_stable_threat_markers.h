#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>

namespace usp_stable_threat_markers {

static constexpr size_t CAPACITY = 12;

/** One fully-rendered marker state, separate from source ordering. */
struct Marker {
  uint32_t id{0};
  int16_t x{0}, y{0};
  int16_t heading{-1};
  uint8_t kind{0}, quality{0};
  uint32_t semantic{0}, border{0};
};

enum class Operation : uint8_t { NONE, DRAW, HIDE };

struct Command {
  Operation operation{Operation::NONE};
  Marker marker{};
};

inline int16_t heading_normalized(int16_t angle) {
  if (angle < 0) return -1;
  return static_cast<int16_t>(angle % 360);
}

inline bool same(const Marker &a, const Marker &b) {
  return a.id == b.id && a.x == b.x && a.y == b.y &&
         heading_normalized(a.heading) == heading_normalized(b.heading) &&
         a.kind == b.kind && a.quality == b.quality &&
         a.semantic == b.semantic && a.border == b.border;
}

/** Assign stable slots by object ID, then produce only changed LVGL operations. */
class Cache {
 public:
  using Commands = std::array<Command, CAPACITY>;

  Commands update(const Marker *items, size_t count) {
    std::array<int8_t, CAPACITY> assigned{};
    assigned.fill(-1);
    std::array<bool, CAPACITY> used{};
    const size_t size = items == nullptr ? 0 : std::min(count, CAPACITY);
    for (size_t index = 0; index < size; ++index) {
      if (items[index].id == 0) continue;
      for (size_t slot = 0; slot < CAPACITY; ++slot) {
        if (used[slot] || !visible_[slot] ||
            previous_[slot].id != items[index].id) continue;
        assigned[index] = static_cast<int8_t>(slot);
        used[slot] = true;
        break;
      }
    }
    for (size_t index = 0; index < size; ++index) {
      if (assigned[index] != -1) continue;
      for (size_t slot = 0; slot < CAPACITY; ++slot) {
        if (used[slot]) continue;
        assigned[index] = static_cast<int8_t>(slot);
        used[slot] = true;
        break;
      }
    }
    return build_(items, size, assigned);
  }

  void reset() { *this = Cache{}; }

 private:
  Commands build_(const Marker *items, size_t size,
                  const std::array<int8_t, CAPACITY> &assigned) {
    Commands output{};
    std::array<Marker, CAPACITY> now{};
    std::array<bool, CAPACITY> shown{};
    for (size_t index = 0; index < size; ++index) {
      const auto slot = static_cast<size_t>(assigned[index]);
      if (slot >= CAPACITY) continue;
      now[slot] = items[index];
      now[slot].heading = heading_normalized(now[slot].heading);
      shown[slot] = true;
    }
    for (size_t slot = 0; slot < CAPACITY; ++slot) {
      if (!shown[slot] && visible_[slot])
        output[slot].operation = Operation::HIDE;
      else if (shown[slot] &&
               (!visible_[slot] || !same(now[slot], previous_[slot])))
        output[slot].operation = Operation::DRAW;
      output[slot].marker = now[slot];
    }
    previous_ = now;
    visible_ = shown;
    return output;
  }

  std::array<Marker, CAPACITY> previous_{};
  std::array<bool, CAPACITY> visible_{};
};

}  // namespace usp_stable_threat_markers
