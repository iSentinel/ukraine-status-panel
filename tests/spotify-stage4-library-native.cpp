// Checks "Like" for the current track: the rules (library_policy.h), the
// stage4 coordinator wiring, and the exact Spotify requests that are sent.
// Uses the HTTP test double; nothing reaches Spotify.
#include "stage4_coordinator.h"
#include "stage4_transport.h"
#include "esp_http_client.h"
#include "playback_model.h"
#include <ArduinoJson.h>
#include <string>
#include <cassert>
#include <cstring>
#include <iostream>

using namespace esphome::usp_spotify_auth;
namespace lib = usp_spotify_library;

namespace {

constexpr char TRACK[] = "spotify:track:4uLU6hMCjMI75M1A2tKUQC";
constexpr char SCOPE[] =
    "user-read-playback-state user-modify-playback-state user-library-read user-library-modify";

void plan_rules() {
  lib::Plan plan;
  plan.session(1, "user-read-playback-state");  // old sign-in: no library scopes
  assert(!plan.can_read() && !plan.can_change());
  assert(plan.request(1, TRACK, true, 0) == 0 && !plan.needs_read(TRACK));
  plan.session(1, SCOPE);
  assert(plan.can_read() && plan.can_change());
  assert(plan.request(2, TRACK, true, 0) == 0);                       // other sign-in
  assert(plan.request(1, "spotify:episode:abc", true, 0) == 0);       // not a track
  assert(plan.request(1, "spotify:track:a%2Fb", true, 0) == 0);       // unsafe text
  const auto ticket = plan.request(1, TRACK, true, 100);
  assert(ticket && plan.request(1, TRACK, true, 100) == 0);          // one tap at a time
  lib::ChangeRequest taken{};
  assert(plan.take(1, 200, &taken) && taken.save && taken.ticket == ticket);
  assert(plan.current(1, taken, 300) && !plan.current(2, taken, 300));
  assert(plan.finish(taken, 200, true) && plan.outcome() == lib::Outcome::CONFIRMED);
  assert(plan.saved().known && plan.saved().saved);
  assert(!plan.needs_read(TRACK));  // the tap already told us the answer
  // An old tap is dropped instead of being sent late.
  assert(plan.request(1, TRACK, false, 1000));
  assert(!plan.take(1, 1000 + lib::REQUEST_TTL_MS, &taken));
  // A failed removal keeps the old state.
  assert(plan.request(1, TRACK, false, 5000) && plan.take(1, 5001, &taken));
  assert(plan.finish(taken, 429, true) && plan.outcome() == lib::Outcome::RATE_LIMIT);
  assert(plan.saved().saved);
}

void reads_and_answers() {
  lib::Plan plan;
  plan.session(1, SCOPE);
  assert(plan.needs_read(TRACK) && !plan.needs_read(""));
  plan.read_result(1, TRACK, true, false);
  assert(!plan.needs_read(TRACK) && plan.saved().known && !plan.saved().saved);
  plan.read_result(1, "spotify:track:other1", false, true);  // failed read
  assert(!plan.saved().known && !plan.saved().saved && plan.needs_read(TRACK));
  bool saved = false;
  assert(lib::parse_contains("[true]", 6, &saved) && saved);
  assert(lib::parse_contains(" [ false ]\n", 11, &saved) && !saved);
  for (const char *bad : {"", "[]", "[true,false]", "true", "[1]", "{\"a\":true}"})
    assert(!lib::parse_contains(bad, std::strlen(bad), &saved));
}

void button_view() {
  lib::Saved saved{};
  std::strcpy(saved.uri.data(), TRACK);
  saved.known = true;
  saved.saved = true;
  auto view = lib::view_for(saved, TRACK, true);
  assert(view.available && view.known && view.saved);
  view = lib::view_for(saved, "spotify:track:another1", true);  // track changed
  assert(view.available && !view.known && !view.saved);
  assert(!lib::view_for(saved, TRACK, false).available);        // no permission
  assert(!lib::view_for(saved, "", true).available);            // nothing playing
}

void coordinator_family() {
  usp_spotify_controls::Coordinator player;
  usp_spotify_stage4_binding::Coordinator stage4(player);
  stage4.session(1, SCOPE);
  assert(stage4.library_can_change() && stage4.library_needs_read(1, TRACK));
  stage4.library_read(1, TRACK, true, true);
  assert(stage4.library_saved(1).saved && !stage4.library_saved(2).known);
  stage4.session(2, "user-read-playback-state");  // signed in again without them
  assert(!stage4.library_can_change() && !stage4.library_saved(2).known);
}

bool like_current(void *gate, const lib::ChangeRequest &request) {
  return *static_cast<bool *>(gate) && request.ticket == 7;
}

void transport_requests() {
  IdfStage4Transport transport;
  bool gate = true;
  char body[STAGE4_LIBRARY_BODY]{};
  http_fixture::reset();
  http_fixture::split_spotify = true;
  http_fixture::player_status = 200;
  http_fixture::player_response = "[true]";
  auto result = transport.library_contains(TRACK, "access_A", body, sizeof(body));
  assert(result.attempted && result.status == 200 && result.complete);
  assert(http_fixture::requests[0].url ==
         "https://api.spotify.com/v1/me/library/contains?uris=spotify%3Atrack%3A4uLU6hMCjMI75M1A2tKUQC");
  assert(http_fixture::requests[0].method == HTTP_METHOD_GET);
  lib::ChangeRequest request{};
  request.ticket = 7;
  request.expires_at = 2000;
  std::strcpy(request.uri.data(), TRACK);
  for (const bool save : {true, false}) {
    http_fixture::reset();
    http_fixture::split_spotify = true;
    http_fixture::control_status = 200;
    request.save = save;
    result = transport.library_change(request, "access_A", like_current, &gate);
    assert(result.attempted && result.status == 200 && result.complete);
    assert(http_fixture::requests[0].url ==
           "https://api.spotify.com/v1/me/library?uris=spotify%3Atrack%3A4uLU6hMCjMI75M1A2tKUQC");
    assert(http_fixture::requests[0].method == (save ? HTTP_METHOD_PUT : HTTP_METHOD_DELETE));
    assert(http_fixture::requests[0].headers.at("Authorization") == "Bearer access_A");
  }
  gate = false;  // the tap is no longer current: nothing is sent
  http_fixture::reset();
  result = transport.library_change(request, "access_A", like_current, &gate);
  assert(!result.attempted && http_fixture::requests.empty());
  std::strcpy(request.uri.data(), "spotify:episode:abc");  // never sent
  gate = true;
  assert(!transport.library_change(request, "access_A", like_current, &gate).attempted);
}

namespace lists = usp_spotify_library_lists;

/** Parse one JSON text with the given list parser. */
template <class Parser>
bool parse_json(const char *json, Parser parser, lists::List *out) {
  JsonDocument document;
  const auto filter = lists::answer_filter();  // the same as on the panel
  if (deserializeJson(document, json, DeserializationOption::Filter(filter)) !=
      DeserializationError::Ok) return false;
  static lists::CoverUrls covers;
  return parser(document.as<JsonObjectConst>(), out, &covers);
}

void list_parsing() {
  lists::List list;
  const char *playlists = R"({"items":[
      {"name":"Morning","uri":"spotify:playlist:37i9dQZF1DX0","owner":{"display_name":"Evgen"}},
      {"name":"Broken","uri":"spotify:album:abc"},
      {"name":"No owner","uri":"spotify:playlist:abc123"},
      {"uri":"spotify:playlist:noname1"}]})";
  assert(parse_json(playlists, lists::parse_playlists, &list));
  assert(list.valid && list.kind == lists::Kind::PLAYLISTS && list.count == 2);
  assert(std::string(list.rows[0].subtitle.data()) == "Evgen" && list.rows[1].subtitle[0] == 0);
  std::string recent = R"({"items":[)";
  for (int i = 0; i < 12; ++i) {
    // Each track twice in a row: repeats are dropped, at most MAX_ROWS kept.
    for (int copy = 0; copy < 2; ++copy) {
      recent += R"({"track":{"name":"Song )" + std::to_string(i) +
          R"(","uri":"spotify:track:id)" + std::to_string(i) +
          R"(","artists":[{"name":"Band"}]}},)";
    }
  }
  recent += R"({"track":{"name":"Episode","uri":"spotify:episode:x1"}}]})";
  assert(parse_json(recent.c_str(), lists::parse_recent, &list));
  assert(list.kind == lists::Kind::RECENT && list.count == lists::MAX_ROWS);
  assert(std::string(list.rows[1].uri.data()) == "spotify:track:id1");
  assert(std::string(list.rows[1].subtitle.data()) == "Band");
  assert(!parse_json(R"({"nothing":[]})", lists::parse_playlists, &list) && !list.valid);
  assert(lists::playable_uri("spotify:playlist:abc") && lists::playable_uri("spotify:track:abc"));
  assert(!lists::playable_uri("spotify:artist:abc") && !lists::playable_uri("spotify:track:a b"));
}

void play_now_coordinator() {
  usp_spotify_controls::Coordinator player;
  usp_spotify_stage4_binding::Coordinator stage4(player);
  player.session(1, true);
  player.facts(1, {1000, 0x0F, true, true, false, false});
  stage4.session(1, SCOPE);
  // Without fresh facts about an active device nothing is accepted.
  assert(stage4.request_play(1, "spotify:playlist:abc", 1000) == 0);
  stage4.queue_facts(1, {1000, true, true, false});
  assert(stage4.request_play(1, "spotify:artist:abc", 1001) == 0);  // not playable
  assert(stage4.request_play(1, "spotify:playlist:abc", 1001) != 0);
  assert(stage4.family() == usp_spotify_stage4_binding::Family::PLAY);
  assert(stage4.request_like(1, TRACK, true, 1001) == 0);  // one action at a time
  usp_spotify_queue::AddRequest taken{};
  assert(stage4.take_play(1, 1002, &taken) && stage4.current_play(1, taken, 1002));
  assert(stage4.finish_play(1, taken, 204, true, true, false, false, 0, 1003));
  assert(stage4.family() == usp_spotify_stage4_binding::Family::NONE);
  // Like goes through the same single slot afterwards.
  assert(stage4.request_like(1, TRACK, true, 1004) != 0);
  usp_spotify_library::ChangeRequest like{};
  assert(stage4.take_library(1, 1005, &like) && stage4.current(1, like, 1005));
  assert(stage4.finish(1, like, 200, true, true, false, false, 0, 1006));
  assert(stage4.library_saved(1).saved);
}

bool play_current(void *gate, const usp_spotify_queue::AddRequest &request) {
  return *static_cast<bool *>(gate) && request.ticket == 9;
}

void play_and_list_requests() {
  IdfStage4Transport transport;
  bool gate = true;
  usp_spotify_queue::AddRequest request{};
  request.ticket = 9;
  request.expires_at = 2000;
  const char *cases[][2] = {
      {"spotify:playlist:abc123", R"({"context_uri":"spotify:playlist:abc123"})"},
      {"spotify:track:xyz789", R"({"uris":["spotify:track:xyz789"]})"}};
  for (const auto &item : cases) {
    std::strcpy(request.uri.data(), item[0]);
    http_fixture::reset();
    http_fixture::split_spotify = true;
    http_fixture::control_status = 204;
    const auto result = transport.play(request, "access_A", play_current, &gate);
    assert(result.attempted && result.status == 204 && result.complete);
    assert(http_fixture::requests[0].url == "https://api.spotify.com/v1/me/player/play");
    assert(http_fixture::requests[0].method == HTTP_METHOD_PUT);
    assert(http_fixture::posted == item[1]);
  }
  std::strcpy(request.uri.data(), "spotify:artist:abc");
  http_fixture::reset();
  assert(!transport.play(request, "access_A", play_current, &gate).attempted);
  char body[256]{};
  const struct { lists::Kind kind; const char *url; } reads[] = {
      {lists::Kind::PLAYLISTS, "https://api.spotify.com/v1/me/playlists?limit=8"},
      {lists::Kind::RECENT, "https://api.spotify.com/v1/me/player/recently-played?limit=20"}};
  for (const auto &read : reads) {
    http_fixture::reset();
    http_fixture::split_spotify = true;
    http_fixture::player_status = 200;
    http_fixture::player_response = R"({"items":[]})";
    assert(transport.library_list(read.kind, "access_A", body, sizeof(body)).attempted);
    assert(http_fixture::requests[0].url == read.url);
  }
}

void playback_keeps_track_uri() {
  const char *json = R"({"is_playing":true,"progress_ms":1,"device":null,"item":{
      "type":"track","name":"Song","duration_ms":1000,"uri":"spotify:track:4uLU6hMCjMI75M1A2tKUQC",
      "album":{"name":"Album","images":[]},"artists":[{"name":"Band"}]},
      "context":{"type":"playlist","uri":"spotify:playlist:37i9dQZF1DX0"}})";
  JsonDocument document;
  assert(deserializeJson(document, json) == DeserializationError::Ok);
  usp_spotify_playback::PlaybackSnapshot snapshot{};
  const bool parsed = usp_spotify_playback::parse_playback(document.as<JsonObjectConst>(), &snapshot);
  assert(parsed && std::string(snapshot.item_uri.data()) == TRACK);
  assert(std::string(snapshot.playlist_uri.data()) == "spotify:playlist:37i9dQZF1DX0");
  usp_spotify_playback::PlaybackSnapshot other{};
  usp_spotify_playback::detail::copy_track_uri(JsonVariantConst(), &other);
  assert(other.item_uri[0] == 0);
}

}  // namespace

int main() {
  plan_rules();
  reads_and_answers();
  button_view();
  coordinator_family();
  transport_requests();
  list_parsing();
  play_now_coordinator();
  play_and_list_requests();
  playback_keeps_track_uri();
  std::cout << "SPOTIFY_STAGE4_LIBRARY=PASS rules reads view coordinator transport lists play\n";
  return 0;
}
