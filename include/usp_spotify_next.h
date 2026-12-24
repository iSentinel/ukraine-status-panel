#pragma once
/** The "Next: ..." line of the player: when to ask for it and what to show. */

#include "esphome/components/usp_spotify_auth/playback_model.h"
#include "esphome/components/usp_spotify_auth/queue_policy.h"

#include <cstring>
#include <string>

namespace usp_spotify_next {

constexpr uint32_t RETRY_MS = 10000;
constexpr uint32_t REFRESH_MS = 60000;
constexpr uint8_t TRIES = 2;

/** Remembers for which track the queue was asked and how often. */
struct Asked {
  uint64_t track{0};
  uint32_t at{0};
  uint8_t tries{0};
};

/** The queue answer belongs to the track that is playing now. */
inline bool matches(const usp_spotify_queue::Queue &queue,
                    const usp_spotify_playback::PlaybackSnapshot &playing) {
  return queue.valid && queue.has_current && playing.has_item &&
         std::strcmp(queue.current.name.data(), playing.item_name.data()) == 0;
}

/**
 * Ask once per track, try once more when the answer is about another track,
 * and once a minute because the owner may change the queue on the phone.
 */
inline bool due(const Asked &asked, uint64_t track, bool matched, uint32_t now) {
  if (track != asked.track) return true;
  const uint32_t passed = now - asked.at;
  if (passed >= REFRESH_MS) return true;
  return !matched && asked.tries < TRIES && passed >= RETRY_MS;
}

inline void remember(Asked *asked, uint64_t track, uint32_t now) {
  asked->tries = track == asked->track ? asked->tries + 1 : 1;
  asked->track = track;
  asked->at = now;
}

/** "Next: name · artist", or empty when it is not known. */
inline std::string line(const usp_spotify_queue::Queue &queue, unsigned language) {
  if (queue.count == 0) return "";
  const auto &item = queue.items[0];
  std::string text = language == 1 ? "Далее: " : language == 2 ? "Next: " : "Далі: ";
  text += item.name.data();
  if (item.subtitle[0] != 0) text += std::string(" · ") + item.subtitle.data();
  return text;
}

}  // namespace usp_spotify_next
