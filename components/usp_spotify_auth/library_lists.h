#pragma once
// "Library" window: the user's playlists and recently played tracks, and
// "play now" for one of them.
//
// Spotify answers are parsed into small fixed-size lists. A broken entry is
// skipped, so one odd playlist does not hide the others. Only addresses of
// the form "spotify:playlist:<id>" and "spotify:track:<id>" are kept, so
// nothing else can ever be sent back to Spotify.
#include "queue_policy.h"
#include <ArduinoJson.h>
#include <array>
#include <cstdint>
#include <string_view>

namespace usp_spotify_library_lists {
constexpr size_t MAX_ROWS = 8;
constexpr size_t MAX_URI = 48;  // "spotify:playlist:" + 22-character id = 39
constexpr size_t MAX_NAME = 80;
constexpr size_t MAX_SUBTITLE = 64;
/// How many entries Spotify is asked for. Recent plays repeat a lot, so more
/// are asked and repeats are dropped.
constexpr unsigned PLAYLIST_LIMIT = MAX_ROWS;
constexpr unsigned RECENT_LIMIT = 30;

enum class Kind : uint8_t { PLAYLISTS = 0, RECENT = 1 };

struct Row {
  std::array<char, MAX_URI + 1> uri{};
  std::array<char, MAX_NAME + 1> name{};
  std::array<char, MAX_SUBTITLE + 1> subtitle{};
};

struct List {
  std::array<Row, MAX_ROWS> rows{};
  uint8_t count{0};
  bool valid{false};
  bool needs_sign_in{false};  // the sign-in lacks the permission for this list
  Kind kind{Kind::PLAYLISTS};
  void clear() { *this = List{}; }
};

/// "spotify:<type>:<letters and digits>" with a short id.
inline bool typed_uri(std::string_view uri, std::string_view prefix) {
  if (uri.size() <= prefix.size() || uri.size() > MAX_URI || uri.substr(0, prefix.size()) != prefix)
    return false;
  for (const unsigned char ch : uri.substr(prefix.size())) {
    const bool ok = (ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z');
    if (!ok) return false;
  }
  return true;
}
inline bool playlist_uri(std::string_view uri) { return typed_uri(uri, "spotify:playlist:"); }
inline bool track_uri(std::string_view uri) { return typed_uri(uri, "spotify:track:"); }
/// Addresses "play now" accepts: a whole playlist or a single track.
inline bool playable_uri(std::string_view uri) { return playlist_uri(uri) || track_uri(uri); }

/// "Play now" uses the same one-tap rules as adding to the queue.
using PlayPlan = usp_spotify_queue::BasicAddPlan<playable_uri>;

namespace detail {
/// Fill one row; the subtitle is optional (empty when missing).
inline bool fill_row(std::string_view uri, std::string_view name, std::string_view subtitle, Row *row) {
  Row next{};
  if (!usp_spotify_queue::copy_ascii(next.uri, uri) || !usp_spotify_queue::copy_utf8(next.name, name) ||
      !usp_spotify_queue::copy_utf8(next.subtitle, subtitle))
    return false;
  *row = next;
  return true;
}

/// True when this address is already in the list (recent plays repeat).
inline bool listed(const List &list, std::string_view uri) {
  for (uint8_t i = 0; i < list.count; ++i)
    if (std::string_view(list.rows[i].uri.data()) == uri) return true;
  return false;
}

/// Add one entry when it is valid and new; returns false when the list is full.
inline bool add(List *list, std::string_view uri, std::string_view name, std::string_view subtitle) {
  if (list->count >= MAX_ROWS) return false;
  if (!listed(*list, uri) && fill_row(uri, name, subtitle, &list->rows[list->count])) ++list->count;
  return true;
}
}  // namespace detail

/// Parse GET /v1/me/playlists: {"items":[{"name","uri","owner":{"display_name"}}]}.
inline bool parse_playlists(JsonObjectConst root, List *out) {
  if (out == nullptr) return false;
  out->clear();
  JsonArrayConst items = root["items"].as<JsonArrayConst>();
  if (root.isNull() || items.isNull()) return false;
  for (JsonObjectConst item : items) {
    std::string_view uri, name, owner;
    if (!usp_spotify_queue::text(item["uri"], &uri) || !playlist_uri(uri) ||
        !usp_spotify_queue::text(item["name"], &name)) continue;
    usp_spotify_queue::text(item["owner"]["display_name"], &owner);  // optional
    if (!detail::add(out, uri, name, owner)) break;
  }
  out->kind = Kind::PLAYLISTS;
  out->valid = true;
  return true;
}

/// Parse GET /v1/me/player/recently-played: {"items":[{"track":{"name","uri","artists"}}]}.
inline bool parse_recent(JsonObjectConst root, List *out) {
  if (out == nullptr) return false;
  out->clear();
  JsonArrayConst items = root["items"].as<JsonArrayConst>();
  if (root.isNull() || items.isNull()) return false;
  for (JsonObjectConst item : items) {
    JsonObjectConst track = item["track"].as<JsonObjectConst>();
    std::string_view uri, name, artist;
    if (track.isNull() || !usp_spotify_queue::text(track["uri"], &uri) || !track_uri(uri) ||
        !usp_spotify_queue::text(track["name"], &name)) continue;
    usp_spotify_queue::text(track["artists"][0]["name"], &artist);  // optional
    if (!detail::add(out, uri, name, artist)) break;
  }
  out->kind = Kind::RECENT;
  out->valid = true;
  return true;
}

static_assert(sizeof(List) <= 1700, "Library list must stay small");
}  // namespace usp_spotify_library_lists
