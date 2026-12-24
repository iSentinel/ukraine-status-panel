#pragma once
/** Jump back or forward inside a podcast episode. */

#include "esphome/components/usp_spotify_auth/playback_model.h"

#include <algorithm>
#include <cstdint>

namespace usp_spotify_skip {

constexpr int SECONDS = 15;

/**
 * New position in milliseconds. since_ms is the age of the last answer, so
 * the jump starts from what is heard now. The first and the last moment are
 * avoided: Spotify would restart or finish the episode there.
 */
inline uint32_t target(const usp_spotify_playback::PlaybackSnapshot &episode,
                       uint32_t since_ms, int seconds) {
  const int64_t now = int64_t{episode.progress_ms} +
      (episode.is_playing ? since_ms : 0U);
  const int64_t last = std::max<int64_t>(1, int64_t{episode.duration_ms} - 1000);
  return static_cast<uint32_t>(
      std::clamp<int64_t>(now + int64_t{seconds} * 1000, 1, last));
}

}  // namespace usp_spotify_skip
