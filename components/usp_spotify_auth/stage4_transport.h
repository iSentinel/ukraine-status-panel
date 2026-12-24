#pragma once
#include "device_transfer_plan.h"
#include "value_control_policy.h"
#include "mode_control_policy.h"
#include "queue_policy.h"
#include "library_policy.h"
#include "library_lists.h"
#include <cstddef>
#include <cstdint>
#include <string_view>

namespace esphome::usp_spotify_auth {
constexpr size_t STAGE4_DEVICE_BODY=16384;
/** Twenty tracks take about 80 KB; podcast descriptions can take twice that. */
constexpr size_t STAGE4_QUEUE_BODY=256*1024;
/** Twenty recently played tracks come with long country lists. */
constexpr size_t STAGE4_LIST_BODY=160*1024;
struct Stage4HttpResult {
  bool attempted{false};int status{0};bool retry_known{false},retry_excessive{false};
  uint32_t retry_seconds{0};bool complete{false};size_t size{0};
};
using TransferCurrent=bool (*)(void *,const usp_spotify_devices::TransferRequest &);
using ValueCurrent=bool (*)(void *,const usp_spotify_value_controls::Request &);
using ModeCurrent=bool (*)(void *,const usp_spotify_modes::Request &);
using QueueCurrent=bool (*)(void *,const usp_spotify_queue::AddRequest &);
using LibraryCurrent=bool (*)(void *,const usp_spotify_library::ChangeRequest &);
/** The answer to "is this track liked?" is a tiny JSON array such as [true]. */
constexpr size_t STAGE4_LIBRARY_BODY=64;
class IdfStage4Transport {
 public:
  static bool available();
  Stage4HttpResult devices(std::string_view,char *,size_t);
  Stage4HttpResult queue(std::string_view,char *,size_t);
  Stage4HttpResult transfer(const usp_spotify_devices::TransferRequest &,std::string_view,TransferCurrent,void *);
  Stage4HttpResult value(const usp_spotify_value_controls::Request &,std::string_view,ValueCurrent,void *);
  Stage4HttpResult mode(const usp_spotify_modes::Request &,std::string_view,ModeCurrent,void *);
  Stage4HttpResult queue_add(const usp_spotify_queue::AddRequest &,std::string_view,QueueCurrent,void *);
  /** Ask whether one track is in Liked Songs (GET /v1/me/library/contains). */
  Stage4HttpResult library_contains(std::string_view uri,std::string_view token,char *body,size_t capacity);
  /** Save (PUT) or remove (DELETE) one track in Liked Songs (/v1/me/library). */
  /** Read the user's playlists or recently played tracks (GET, JSON). */
  Stage4HttpResult library_list(usp_spotify_library_lists::Kind kind,std::string_view token,char *body,size_t capacity);
  /** Play one playlist or track now on the active device (PUT /v1/me/player/play). */
  Stage4HttpResult play(const usp_spotify_queue::AddRequest &,std::string_view,QueueCurrent,void *);
  Stage4HttpResult library_change(const usp_spotify_library::ChangeRequest &,std::string_view,LibraryCurrent,void *);
};
}  // namespace esphome::usp_spotify_auth
