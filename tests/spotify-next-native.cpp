// Checks of the "Next" line, the podcast jump and the poll near a track end.
#include "usp_spotify_next.h"
#include "esphome/components/usp_spotify_auth/playback_worker_engine.h"
#include "usp_spotify_skip.h"

#include <cassert>

namespace next_line = usp_spotify_next;
using usp_spotify_playback::ItemType;
using usp_spotify_playback::PlaybackSnapshot;

/** One question per track, one repeat, then once a minute. */
void asks_rarely() {
  next_line::Asked asked;
  assert(next_line::due(asked, 7, false, 1000));
  next_line::remember(&asked, 7, 1000);
  assert(!next_line::due(asked, 7, false, 5000));
  assert(next_line::due(asked, 7, false, 11000));
  assert(!next_line::due(asked, 7, true, 11000));
  next_line::remember(&asked, 7, 11000);
  assert(!next_line::due(asked, 7, false, 30000));
  assert(next_line::due(asked, 7, true, 71000));
  assert(next_line::due(asked, 8, true, 11001));
}

/** The line is shown only for the track that is playing. */
void shows_right_track() {
  static usp_spotify_queue::Queue queue;
  PlaybackSnapshot playing;
  playing.has_item = true;
  usp_spotify_queue::copy_utf8(playing.item_name, "Song A");
  assert(!next_line::matches(queue, playing));
  queue.valid = queue.has_current = true;
  usp_spotify_queue::copy_utf8(queue.current.name, "Song A");
  assert(next_line::matches(queue, playing));
  assert(next_line::line(queue, 2).empty());
  queue.count = 1;
  usp_spotify_queue::copy_utf8(queue.items[0].name, "Song B");
  assert(next_line::line(queue, 2) == "Next: Song B");
  usp_spotify_queue::copy_utf8(queue.items[0].subtitle, "Band");
  assert(next_line::line(queue, 1) == "Далее: Song B · Band");
  usp_spotify_queue::copy_utf8(queue.current.name, "Song C");
  assert(!next_line::matches(queue, playing));
}

/** A podcast jumps by 15 seconds and never past its ends. */
void podcast_jump() {
  using usp_spotify_skip::target;
  PlaybackSnapshot episode;
  episode.type = ItemType::EPISODE;
  episode.duration_ms = 600000;
  episode.progress_ms = 100000;
  assert(target(episode, 0, 15) == 115000);
  assert(target(episode, 2000, -15) == 85000);
  episode.is_playing = true;
  assert(target(episode, 2000, -15) == 87000);
  episode.progress_ms = 5000;
  assert(target(episode, 0, -15) == 1);
  episode.progress_ms = 595000;
  assert(target(episode, 0, 15) == 599000);
}

/** Just before the end of a track the next question comes right after it. */
void poll_after_track_end() {
  using usp_spotify_playback_worker::poll_delay;
  PlaybackSnapshot song;
  song.has_item = song.is_playing = true;
  song.duration_ms = 200000;
  song.progress_ms = 100000;
  assert(poll_delay(song) == 5000);
  song.progress_ms = 198000;
  assert(poll_delay(song) == 2700);
  song.progress_ms = 200000;
  assert(poll_delay(song) == 1000);
  song.is_playing = false;
  assert(poll_delay(song) == 5000);
  song.is_playing = true;
  song.duration_ms = 0;
  assert(poll_delay(song) == 5000);
}

int main() {
  asks_rarely();
  shows_right_track();
  podcast_jump();
  poll_after_track_end();
}
