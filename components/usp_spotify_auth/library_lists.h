#pragma once
// "Library" window: the user's playlists and recently played tracks, and
// "play now" for one of them.
//
// Spotify answers are parsed into small fixed-size lists. A broken entry is
// skipped, so one odd playlist does not hide the others. Only addresses of
// the form "spotify:playlist:<id>" and "spotify:track:<id>" are kept, so
// nothing else can ever be sent back to Spotify.
#include "artwork_request_plan.h"
#include "queue_policy.h"
#include <ArduinoJson.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <string_view>

namespace usp_spotify_library_lists {
constexpr size_t MAX_ROWS = 8;
constexpr size_t MAX_URI = 48;  // "spotify:playlist:" + 22-character id = 39
constexpr size_t MAX_NAME = 80;
constexpr size_t MAX_SUBTITLE = 64;
/// How many entries Spotify is asked for. Recent plays repeat a lot, so more
/// are asked and repeats are dropped.
constexpr unsigned PLAYLIST_LIMIT = MAX_ROWS;
constexpr unsigned RECENT_LIMIT = 20;

enum class Kind : uint8_t { PLAYLISTS = 0, RECENT = 1 };

struct Row {
  std::array<char, MAX_URI + 1> uri{};
  std::array<char, MAX_NAME + 1> name{};
  std::array<char, MAX_SUBTITLE + 1> subtitle{};
  uint64_t cover_key{0};  // short number made from the cover address; 0 = no cover
};
/// Cover addresses of the rows. Only the Spotify worker needs them.
using CoverUrls = std::array<std::array<char, usp_spotify_artwork::MAX_URL + 1>, MAX_ROWS>;
/// Covers are shown as squares of this many pixels.
constexpr uint32_t COVER_EDGE = 84;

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

/// Pick the smallest cover that is still sharp on screen. Spotify may leave
/// out the size; then the first address is used.
inline std::string_view cover_url(JsonArrayConst images) {
  std::string_view best;
  uint32_t best_edge = 0;
  for (JsonObjectConst image : images) {
    std::string_view url;
    if (!usp_spotify_queue::text(image["url"], &url) || !usp_spotify_artwork::allowed_url(url)) continue;
    const uint32_t edge = image["width"] | 0U;
    const bool sharper = best_edge < COVER_EDGE && edge > best_edge;
    const bool smaller = edge >= COVER_EDGE && edge < best_edge;
    if (!best.empty() && !sharper && !smaller) continue;
    best = url;
    best_edge = edge;
  }
  return best;
}

/// Covers uploaded by users exist in several forms that differ in four
/// characters of the address. Spotify may name the WebP one, which this panel
/// cannot show; the same cover as a JPEG is next to it.
inline void prefer_jpeg(char *url) {
  constexpr std::string_view webp = "/image/ab67706c0000d72c", jpeg = "/image/ab67706c0000da84";
  char *found = std::strstr(url, webp.data());
  if (found != nullptr) std::memcpy(found, jpeg.data(), jpeg.size());
}

/// Short number for a text; 0 only for an empty one.
inline uint64_t text_key(std::string_view text) {
  if (text.empty()) return 0;
  uint64_t hash = 1469598103934665603ULL;
  for (const unsigned char ch : text) hash = (hash ^ ch) * 1099511628211ULL;
  return hash == 0 ? 1 : hash;
}

/// Add one entry when it is valid and new; returns false when the list is full.
inline bool add(List *list, CoverUrls *covers, std::string_view uri, std::string_view name,
                std::string_view subtitle, JsonArrayConst images) {
  if (list->count >= MAX_ROWS) return false;
  auto &row = list->rows[list->count];
  if (listed(*list, uri) || !fill_row(uri, name, subtitle, &row)) return true;
  const auto url = cover_url(images);
  auto &target = (*covers)[list->count];
  target.fill(0);
  std::copy(url.begin(), url.end(), target.begin());
  prefer_jpeg(target.data());
  row.cover_key = text_key(target.data());
  ++list->count;
  return true;
}
}  // namespace detail

/// Fields that are kept while reading an answer. Spotify also sends long lists
/// (for example countries) that the window does not need.
inline JsonDocument answer_filter() {
  JsonDocument filter;
  JsonObject item = filter["items"].add<JsonObject>();
  item["name"] = true;
  item["uri"] = true;
  item["images"] = true;
  item["owner"]["display_name"] = true;
  JsonObject track = item["track"].to<JsonObject>();
  track["name"] = true;
  track["uri"] = true;
  track["artists"][0]["name"] = true;
  track["album"]["images"] = true;
  return filter;
}

/// Parse GET /v1/me/playlists: {"items":[{"name","uri","owner":{"display_name"},"images"}]}.
inline bool parse_playlists(JsonObjectConst root, List *out, CoverUrls *covers) {
  if (out == nullptr || covers == nullptr) return false;
  out->clear();
  JsonArrayConst items = root["items"].as<JsonArrayConst>();
  if (root.isNull() || items.isNull()) return false;
  for (JsonObjectConst item : items) {
    std::string_view uri, name, owner;
    if (!usp_spotify_queue::text(item["uri"], &uri) || !playlist_uri(uri) ||
        !usp_spotify_queue::text(item["name"], &name)) continue;
    usp_spotify_queue::text(item["owner"]["display_name"], &owner);  // optional
    if (!detail::add(out, covers, uri, name, owner, item["images"].as<JsonArrayConst>())) break;
  }
  out->kind = Kind::PLAYLISTS;
  out->valid = true;
  return true;
}

/// Parse GET /v1/me/player/recently-played: {"items":[{"track":{"name","uri","artists","album":{"images"}}}]}.
inline bool parse_recent(JsonObjectConst root, List *out, CoverUrls *covers) {
  if (out == nullptr || covers == nullptr) return false;
  out->clear();
  JsonArrayConst items = root["items"].as<JsonArrayConst>();
  if (root.isNull() || items.isNull()) return false;
  for (JsonObjectConst item : items) {
    JsonObjectConst track = item["track"].as<JsonObjectConst>();
    std::string_view uri, name, artist;
    if (track.isNull() || !usp_spotify_queue::text(track["uri"], &uri) || !track_uri(uri) ||
        !usp_spotify_queue::text(track["name"], &name)) continue;
    usp_spotify_queue::text(track["artists"][0]["name"], &artist);  // optional
    if (!detail::add(out, covers, uri, name, artist, track["album"]["images"].as<JsonArrayConst>())) break;
  }
  out->kind = Kind::RECENT;
  out->valid = true;
  return true;
}

/// First letter or digit of a name as a capital letter, for the coloured tile.
/// Only characters that the panel font has; emoji and signs are skipped.
inline void first_letter(const char *name, char (&out)[3]) {
  out[0] = out[1] = out[2] = 0;
  for (const auto *p = reinterpret_cast<const unsigned char *>(name); *p != 0; ++p) {
    if ((*p >= '0' && *p <= '9') || (*p >= 'A' && *p <= 'Z') || (*p >= 'a' && *p <= 'z')) {
      out[0] = char(*p >= 'a' ? *p - 32 : *p);
      return;
    }
    if (*p < 0xD0 || *p > 0xD2 || p[1] == 0) continue;
    uint32_t code = uint32_t(*p & 0x1F) << 6 | (p[1] & 0x3F);  // Cyrillic, two bytes
    if (code >= 0x430 && code <= 0x44F) code -= 0x20;
    else if (code >= 0x450 && code <= 0x45F) code -= 0x50;
    else if (code == 0x491) code = 0x490;
    const bool known = (code >= 0x410 && code <= 0x42F) || code == 0x401 || code == 0x404 ||
        code == 0x406 || code == 0x407 || code == 0x490;
    if (!known) continue;
    out[0] = char(0xC0 | code >> 6);
    out[1] = char(0x80 | (code & 0x3F));
    return;
  }
}

static_assert(sizeof(List) <= 1750, "Library list must stay small");
}  // namespace usp_spotify_library_lists
