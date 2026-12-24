#pragma once
// Small covers for the "Library" window.
//
// The Spotify worker downloads one cover at a time, shrinks it and leaves it
// in a single "ready" place. The screen task copies it from there into its own
// memory. Nothing new is downloaded until the ready cover has been taken, so
// loading pauses by itself while the window is closed.
#include "artwork_decoder.h"
#include "artwork_request_plan.h"
#include "library_lists.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#if defined(USE_ESP32)
#include "esp_heap_caps.h"
#else
#include <cstdlib>
#endif

namespace usp_spotify_library_covers {
namespace lists = usp_spotify_library_lists;
/// A cover on screen is a square of this many pixels.
constexpr uint32_t EDGE = lists::COVER_EDGE;
constexpr uint32_t CORNER = 12;
/// Picture layout: all colours (2 bytes each), then all opacities (1 byte each).
constexpr size_t COLOR_BYTES = size_t(EDGE) * EDGE * 2;
constexpr size_t PICTURE_BYTES = size_t(EDGE) * EDGE * 3;
/// Covers kept on the screen side: enough for both tabs.
constexpr size_t SLOTS = 2 * lists::MAX_ROWS;
constexpr uint8_t MAX_ATTEMPTS = 3;
constexpr size_t FRAME_BYTES = usp_spotify_artwork_decode::MAX_PIXELS * 2;
constexpr size_t SCRATCH_BYTES = usp_spotify_artwork_decode::MAX_COMPRESSED +
    usp_spotify_artwork_decode::WORKSPACE + FRAME_BYTES + PICTURE_BYTES;

/// One finished cover. `slot` tells the screen which old cover it replaces.
struct Picture {
  uint64_t key;
  uint8_t slot;
  const uint8_t *bytes;
};

/// Large buffers live in external memory only.
inline void *allocate(size_t size) {
#if defined(USE_ESP32)
  return heap_caps_calloc(1, size, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
#else
  return std::calloc(1, size);
#endif
}

/// Opacity of one pixel: 0 outside the rounded corner, 255 inside it.
/// The edge itself is partly see-through, so the corner looks smooth.
inline uint8_t corner_opacity(uint32_t x, uint32_t y) {
  const uint32_t dx = std::min(x, EDGE - 1 - x), dy = std::min(y, EDGE - 1 - y);
  if (dx >= CORNER || dy >= CORNER) return 255;
  uint32_t inside = 0;
  // Look at 16 points of the pixel, in eighths of a pixel.
  for (uint32_t i = 0; i < 16; ++i) {
    const int32_t px = int32_t(CORNER * 8) - int32_t(dx * 8 + 1 + (i % 4) * 2);
    const int32_t py = int32_t(CORNER * 8) - int32_t(dy * 8 + 1 + (i / 4) * 2);
    if (px * px + py * py <= int32_t(CORNER * CORNER * 64)) ++inside;
  }
  return uint8_t(inside * 255 / 16);
}

/// Average colour of a block of RGB565 pixels.
inline uint16_t average(const uint16_t *source, uint32_t stride, uint32_t left, uint32_t top,
                        uint32_t right, uint32_t bottom) {
  uint32_t red = 0, green = 0, blue = 0, count = 0;
  for (uint32_t y = top; y < bottom; ++y) {
    for (uint32_t x = left; x < right; ++x, ++count) {
      const uint16_t color = source[y * stride + x];
      red += color >> 11;
      green += (color >> 5) & 0x3F;
      blue += color & 0x1F;
    }
  }
  if (count == 0) return 0;
  return uint16_t(((red / count) << 11) | ((green / count) << 5) | (blue / count));
}

/// Shrink the middle square of a decoded cover and round its corners.
inline bool shrink(const uint16_t *source, uint32_t width, uint32_t height, uint8_t *output) {
  const uint32_t side = std::min(width, height);
  if (source == nullptr || output == nullptr || side < EDGE) return false;
  const uint32_t x0 = (width - side) / 2, y0 = (height - side) / 2;
  auto *colors = reinterpret_cast<uint16_t *>(output);
  for (uint32_t y = 0; y < EDGE; ++y) {
    for (uint32_t x = 0; x < EDGE; ++x) {
      colors[y * EDGE + x] = average(source, width,
          x0 + x * side / EDGE, y0 + y * side / EDGE,
          x0 + (x + 1) * side / EDGE, y0 + (y + 1) * side / EDGE);
      output[COLOR_BYTES + y * EDGE + x] = corner_opacity(x, y);
    }
  }
  return true;
}

/// Everything except take() belongs to the Spotify worker task.
class Loader {
 public:
  /// The list parser writes cover addresses here before select().
  lists::CoverUrls *urls() { return &urls_; }

  /// Start loading covers for a list that was just read.
  void select(const lists::List &list) {
    for (size_t i = 0; i < lists::MAX_ROWS; ++i)
      wanted_[i] = i < list.count ? list.rows[i].cover_key : 0;
    attempts_.fill(0);
  }

  /// Load at most one cover. `current` returns false when loading must stop,
  /// for example because the user pressed a button.
  template<class Transport, class Decoder>
  void step(Transport &transport, Decoder &decoder, bool (*current)(void *), void *owner) {
    if (ready_.load(std::memory_order_acquire)) return;
    const size_t row = next_row_();
    if (row >= lists::MAX_ROWS || !current(owner) || !ensure_()) return;
    usp_spotify_artwork::Request request{urls_[row], ++ticket_};
    const auto result = transport.perform(request, scratch_,
        usp_spotify_artwork_decode::MAX_COMPRESSED, current, owner);
    if (!result.attempted || result.cancelled) return;  // busy: try again later
    ++attempts_[row];
    // Asking again does not help when there is no such cover, or when the
    // answer was refused by its headers (too large or not a JPEG).
    const bool missing = result.status >= 400 && result.status < 500 &&
        result.status != 408 && result.status != 429;
    const bool refused = result.status == 200 && !result.complete && result.size == 0;
    if (missing || refused) attempts_[row] = MAX_ATTEMPTS;
    if (result.complete) finish_(row, decoder, result.size, current, owner);
  }

  /// Screen task: hand over the ready cover, if there is one.
  template<class Consumer> bool take(Consumer consumer) {
    if (!ready_.load(std::memory_order_acquire)) return false;
    consumer(picture_);
    ready_.store(false, std::memory_order_release);
    return true;
  }

 private:
  bool ensure_() {
    if (scratch_ == nullptr) scratch_ = static_cast<uint8_t *>(allocate(SCRATCH_BYTES));
    return scratch_ != nullptr;
  }
  bool loaded_(uint64_t key) const {
    return std::find(slots_.begin(), slots_.end(), key) != slots_.end();
  }
  /// First row whose cover is known but not loaded yet; MAX_ROWS when none.
  size_t next_row_() const {
    size_t row = 0;
    while (row < lists::MAX_ROWS &&
           (wanted_[row] == 0 || attempts_[row] >= MAX_ATTEMPTS || loaded_(wanted_[row]))) ++row;
    return row;
  }
  /// Oldest slot that the current list does not use. There is always one,
  /// because there are twice as many slots as rows.
  uint8_t free_slot_() {
    do {
      next_slot_ = uint8_t((next_slot_ + 1) % SLOTS);
    } while (slots_[next_slot_] != 0 &&
             std::find(wanted_.begin(), wanted_.end(), slots_[next_slot_]) != wanted_.end());
    return next_slot_;
  }
  template<class Decoder>
  void finish_(size_t row, Decoder &decoder, size_t size, bool (*current)(void *), void *owner) {
    namespace decode = usp_spotify_artwork_decode;
    uint8_t *workspace = scratch_ + decode::MAX_COMPRESSED;
    auto *frame = reinterpret_cast<uint16_t *>(workspace + decode::WORKSPACE);
    uint8_t *small = workspace + decode::WORKSPACE + FRAME_BYTES;
    decode::Image image{};
    const auto decoded = decoder.decode(scratch_, size, workspace, frame, decode::MAX_PIXELS,
                                        image, current, owner);
    if (decoded == decode::Result::CANCELLED) return;
    // A picture this panel cannot decode will not get better: keep the letter.
    attempts_[row] = MAX_ATTEMPTS;
    if (decoded != decode::Result::OK || !shrink(frame, image.width, image.height, small)) return;
    const uint8_t slot = free_slot_();
    slots_[slot] = wanted_[row];
    picture_ = Picture{wanted_[row], slot, small};
    ready_.store(true, std::memory_order_release);
  }

  lists::CoverUrls urls_{};
  std::array<uint64_t, lists::MAX_ROWS> wanted_{};
  std::array<uint8_t, lists::MAX_ROWS> attempts_{};
  std::array<uint64_t, SLOTS> slots_{};  // which cover the screen holds in each slot
  uint8_t next_slot_{SLOTS - 1};
  uint64_t ticket_{0};
  uint8_t *scratch_{nullptr};
  Picture picture_{};
  std::atomic<bool> ready_{false};
};
}  // namespace usp_spotify_library_covers
