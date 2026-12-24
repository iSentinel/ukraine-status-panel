#pragma once
// "Like" for the current track: add it to or remove it from the user's
// Liked Songs (Spotify "library"), and remember whether it is already there.
//
// This file only keeps the rules and the state; the Spotify worker sends the
// HTTPS requests (see stage4_transport.cpp). It never sends a request on its
// own: one tap gives at most one request, and an old tap expires after
// REQUEST_TTL_MS. The caller serializes access (stage4 Coordinator mutex).
#include "control_scope.h"
#include "queue_policy.h"
#include <array>
#include <cstdint>
#include <cstring>
#include <string_view>

namespace usp_spotify_library {
constexpr uint32_t REQUEST_TTL_MS = 3000;
constexpr size_t MAX_URI = usp_spotify_queue::MAX_URI;
using Uri = std::array<char, MAX_URI + 1>;

enum class Phase : uint8_t { IDLE, QUEUED, IN_FLIGHT };
enum class Outcome : uint8_t { NONE, CONFIRMED, REAUTH, FORBIDDEN, RATE_LIMIT, RETRY };

/// True only for "spotify:track:<letters and digits>" (episodes are not liked here).
inline bool track_uri(std::string_view uri) {
  usp_spotify_queue::ItemType type{};
  return usp_spotify_queue::spotify_uri(uri, &type) && type == usp_spotify_queue::ItemType::TRACK;
}

/// Copy a checked track URI; returns false (and leaves `out` empty) otherwise.
inline bool copy_track_uri(Uri &out, std::string_view uri) {
  out.fill(0);
  if (!track_uri(uri)) return false;
  std::memcpy(out.data(), uri.data(), uri.size());
  return true;
}

/// One tap: save (true) or remove (false) one track.
struct ChangeRequest {
  uint64_t ticket{0};
  uint32_t generation{0};
  uint32_t expires_at{0};
  bool save{true};
  Uri uri{};
};

/// What the panel knows about one track being in Liked Songs.
struct Saved {
  Uri uri{};
  bool known{false};  // false until Spotify answered for this track
  bool saved{false};
};

class Plan {
 public:
  /// New sign-in or new permissions: forget everything from the old one.
  void session(uint32_t generation, std::string_view scope) {
    this->generation_ = generation;
    this->read_scope_ = usp_spotify_controls::has_scope(scope, "user-library-read");
    this->change_scope_ = usp_spotify_controls::has_scope(scope, "user-library-modify");
    this->saved_ = {};
    this->outcome_ = Outcome::NONE;
    this->reset_();
  }

  bool can_read() const { return this->read_scope_; }
  bool can_change() const { return this->change_scope_; }
  Saved saved() const { return this->saved_; }
  Outcome outcome() const { return this->outcome_; }

  /// Accept one tap. Returns a ticket, or 0 when the tap is not allowed now.
  uint64_t request(uint32_t generation, std::string_view uri, bool save, uint32_t now) {
    if (generation != this->generation_ || !this->change_scope_ || this->phase_ != Phase::IDLE)
      return 0;
    ChangeRequest next{};
    if (!copy_track_uri(next.uri, uri)) return 0;
    next.ticket = this->next_ticket_++;
    next.generation = generation;
    next.expires_at = now + REQUEST_TTL_MS;
    next.save = save;
    this->request_ = next;
    this->phase_ = Phase::QUEUED;
    this->outcome_ = Outcome::NONE;
    return next.ticket;
  }

  /// The worker takes the queued tap once; an expired tap is dropped.
  bool take(uint32_t generation, uint32_t now, ChangeRequest *out) {
    if (out == nullptr || this->phase_ != Phase::QUEUED) return false;
    if (!this->live_(generation, this->request_, now)) {
      this->reset_();
      return false;
    }
    *out = this->request_;
    this->phase_ = Phase::IN_FLIGHT;
    return true;
  }

  /// Checked again right before the HTTPS request is sent.
  bool current(uint32_t generation, const ChangeRequest &request, uint32_t now) const {
    return this->phase_ == Phase::IN_FLIGHT && this->request_.ticket == request.ticket &&
        this->live_(generation, request, now);
  }

  /// Record Spotify's answer; on success the saved state follows the tap.
  bool finish(const ChangeRequest &request, int status, bool complete) {
    if (this->phase_ != Phase::IN_FLIGHT || this->request_.ticket != request.ticket) return false;
    this->outcome_ = classify_(status, complete);
    if (this->outcome_ == Outcome::CONFIRMED) {
      this->saved_.uri = request.uri;
      this->saved_.known = true;
      this->saved_.saved = request.save;
    }
    this->reset_();
    return true;
  }

  /// True when the saved state of `uri` should be asked from Spotify.
  bool needs_read(std::string_view uri) const {
    return this->read_scope_ && track_uri(uri) && std::string_view(this->saved_.uri.data()) != uri;
  }

  /// Store the answer of a read. A failed read is remembered as "unknown"
  /// so the same track is not asked again and again.
  void read_result(uint32_t generation, std::string_view uri, bool ok, bool saved) {
    if (generation != this->generation_ || !copy_track_uri(this->saved_.uri, uri)) return;
    this->saved_.known = ok;
    this->saved_.saved = ok && saved;
  }

 private:
  bool live_(uint32_t generation, const ChangeRequest &request, uint32_t now) const {
    return generation == this->generation_ && request.generation == generation &&
        this->change_scope_ && static_cast<int32_t>(request.expires_at - now) > 0 &&
        track_uri(request.uri.data());
  }

  /// Spotify answers 200 for a successful save or removal.
  static Outcome classify_(int status, bool complete) {
    if (complete && status == 200) return Outcome::CONFIRMED;
    if (status == 401) return Outcome::REAUTH;
    if (status == 403) return Outcome::FORBIDDEN;
    if (status == 429) return Outcome::RATE_LIMIT;
    return Outcome::RETRY;
  }

  void reset_() {
    this->request_ = {};
    this->phase_ = Phase::IDLE;
  }

  ChangeRequest request_{};
  Saved saved_{};
  uint64_t next_ticket_{1};
  uint32_t generation_{0};
  Phase phase_{Phase::IDLE};
  Outcome outcome_{Outcome::NONE};
  bool read_scope_{false};
  bool change_scope_{false};
};

/// Read the answer of "Check User's Saved Items" for one URI: "[true]" or "[false]".
/// Spaces and line breaks around the value are allowed; anything else is rejected.
inline bool parse_contains(const char *body, size_t size, bool *saved) {
  if (body == nullptr || saved == nullptr) return false;
  std::string_view text(body, size);
  const auto trim = [](std::string_view value) {
    const auto first = value.find_first_not_of(" \t\r\n");
    if (first == std::string_view::npos) return std::string_view{};
    const auto last = value.find_last_not_of(" \t\r\n");
    return value.substr(first, last - first + 1);
  };
  text = trim(text);
  if (text.size() < 2 || text.front() != '[' || text.back() != ']') return false;
  const auto value = trim(text.substr(1, text.size() - 2));
  if (value != "true" && value != "false") return false;
  *saved = value == "true";
  return true;
}

/// What the LCD "Like" button shows for the track that is playing now.
struct View {
  bool available{false};  // a track is playing and the sign-in allows changes
  bool known{false};      // Spotify told us whether it is liked
  bool saved{false};      // it is in Liked Songs
};

/// Combine the current track with what is known; another track is "unknown".
inline View view_for(const Saved &saved, std::string_view current, bool can_change) {
  View view{};
  view.available = can_change && track_uri(current);
  if (view.available && std::string_view(saved.uri.data()) == current) {
    view.known = saved.known;
    view.saved = saved.known && saved.saved;
  }
  return view;
}

static_assert(sizeof(Plan) <= 512, "Like state must stay small");
}  // namespace usp_spotify_library
