// Tests of the alert services: see alert-sources-native.py.
#include "alert_sources.h"
#include "answer_age.h"
#include "gzip_frame.h"
#include "siren_alert_reader.h"

#include <cassert>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
#include <zlib.h>

using namespace esphome::usp_neptun;

namespace {

std::string read_file(const std::string &path) {
  std::ifstream file(path, std::ios::binary);
  assert(file);
  return {std::istreambuf_iterator<char>(file), {}};
}

size_t slot(uint16_t region) {
  return static_cast<size_t>(region_alert_index(region));
}

bool read(const std::string &text, AlertScanResult *result, uint32_t now = 0) {
  JsonDocument doc;
  if (deserializeJson(doc, text, DeserializationOption::Filter(siren_filter())))
    return false;
  return read_siren_alerts(doc, now, result);
}

/// Unpack like the firmware does, with zlib in place of the chip's code.
std::string unpack(const std::string &packed) {
  const auto frame = gzip_frame(
      reinterpret_cast<const uint8_t *>(packed.data()), packed.size());
  assert(frame.valid);
  std::string text(frame.size, '\0');
  z_stream stream{};
  assert(inflateInit2(&stream, -MAX_WBITS) == Z_OK);
  stream.next_in = const_cast<uint8_t *>(frame.packed);
  stream.avail_in = frame.packed_size;
  stream.next_out = reinterpret_cast<uint8_t *>(&text[0]);
  stream.avail_out = text.size();
  assert(inflate(&stream, Z_FINISH) == Z_STREAM_END);
  assert(stream.avail_out == 0 && stream.avail_in == 0);
  inflateEnd(&stream);
  assert(crc32(0, reinterpret_cast<const uint8_t *>(text.data()), text.size()) ==
         frame.crc);
  return text;
}

/// Both services recorded at one moment must show the same regions.
void recorded_lists(const std::string &folder, uint32_t now) {
  AlertScanResult siren;
  assert(read(unpack(read_file(folder + "/siren-all.json.gz")), &siren, now));
  AlertScanner neptun;
  const std::string text = read_file(folder + "/neptun-all.json");
  neptun.feed(text.data(), text.size());
  assert(neptun.complete());
  assert(siren.unknown_regions == 0 && siren.entries > 0);
  for (size_t index = 0; index < REGION_ALERT_COUNT; ++index) {
    if (siren.levels[index] != neptun.result().levels[index])
      std::printf("region slot %zu siren=%u neptun=%u\n", index,
                  siren.levels[index], neptun.result().levels[index]);
    assert(siren.levels[index] == neptun.result().levels[index]);
  }
}

std::string alert(const char *id, const char *type, const char *kind,
                  const char *time, const char *level) {
  return std::string("{\"regionId\":\"") + id + "\",\"activeAlerts\":[{" +
         "\"regionId\":\"" + id + "\",\"regionType\":\"" + type +
         "\",\"type\":\"" + kind + "\",\"lastUpdate\":\"" + time +
         "\",\"activeAlertLevels\":[" + level + "]}]}";
}

void lists() {
  constexpr uint32_t NOW = 1798691463;  // 2026-12-31T04:31:03Z
  const std::string yellow = "{\"alertLevel\":\"Yellow\"}";
  const std::string red = "{\"alertLevel\":\"Red\"}";
  const char *const recent = "2026-12-31T01:00:00Z";
  AlertScanResult result;
  assert(read("[]", &result, NOW) && result.entries == 0);
  assert(read("[" + alert("31", "State", "AIR", recent, yellow.c_str()) + "," +
              alert("44", "District", "AIR", recent, red.c_str()) + "," +
              alert("564", "State", "AIR", recent, yellow.c_str()) + "," +
              alert("22", "State", "ARTILLERY", recent, red.c_str()) + "]",
              &result, NOW));
  assert(result.levels[slot(31)] == 1 && result.levels[slot(9)] == 2);
  assert(result.levels[slot(12)] == 1 && result.levels[slot(22)] == 0);
  // Only a region itself is "the whole region".
  assert(result.whole_regions == 1UL << slot(31));
  // An alert without a level is red; an unknown number is not dropped.
  assert(read("[" + alert("14", "State", "AIR", recent, "") + "]", &result, NOW));
  assert(result.levels[slot(14)] == 2);
  assert(read("[" + alert("5000", "Community", "AIR", recent, "") + "]", &result, NOW));
  assert(result.unknown_regions == 1);
  // A community counts for one day; without a clock it always counts.
  const auto old = "[" + alert("1313", "Community", "AIR", "2026-12-29T01:00:00Z",
                               red.c_str()) + "]";
  assert(read(old, &result, NOW) && result.entries == 0);
  assert(read(old, &result, 0) && result.levels[slot(22)] == 2);
  // A damaged list changes nothing.
  const auto before = result.entries;
  assert(!read("{\"error\":1}", &result) && !read("[{\"regionId\":\"31\"}]", &result));
  assert(!read("[{\"regionId\":\"31\",\"activeAlerts\":[{}]}]", &result));
  assert(result.entries == before);
}

int kyiv(const char *text) {
  JsonDocument doc;
  assert(!deserializeJson(doc, text));
  return read_kyiv_level(doc);
}

void kyiv_answers() {
  assert(kyiv(R"({"current":{"state":0,"causes":[]}})") == 0);
  assert(kyiv(R"({"current":{"state":1,"causes":["drone"]}})") == 1);
  assert(kyiv(R"({"current":{"state":1,"causes":["drone","missile"]}})") == 2);
  assert(kyiv(R"({"current":{"state":1,"causes":[]}})") == 2);
  assert(kyiv(R"({"current":{"state":0,"causes":["drone"]}})") == -1);
  assert(kyiv(R"({"current":{"state":7,"causes":[]}})") == -1);
  assert(kyiv(R"({"current":{"causes":[]}})") == -1);
  assert(kyiv("[]") == -1);
}

void kyiv_joined() {
  constexpr int NONE = KyivCity::NO_ANSWER;
  KyivCity city;
  assert(city.join(NONE, NONE, 0) == NONE);
  assert(city.join(0, NONE, 0) == 0);      // Kyiv Digital alone is enough.
  assert(city.join(0, 1, 0) == 1);         // An alert of either one counts.
  assert(city.join(NONE, 0, 0) == 0);      // The list stands in.
  assert(city.join(2, 0, 1000) == 2);
  // Kyiv Digital is silent: the alert needs three lists over a minute.
  assert(city.join(NONE, NONE, 20000) == 2);
  assert(city.join(NONE, 0, 40000) == 2);
  assert(city.join(NONE, 0, 60000) == 2);
  assert(city.join(NONE, 0, 80000) == 2);
  assert(city.join(NONE, 0, 100000) == 0);
  assert(city.join(NONE, 0, 120000) == 0);
  city.join(2, 0, 200000);
  assert(city.join(0, 0, 220000) == 0);    // Its own all-clear counts at once.
}

void server_changes() {
  ServerChange change;
  RegionLevels levels{};
  uint32_t whole = 0;
  levels[3] = 2;
  whole = 1UL << 3;
  change.apply(ListServer::SIREN, levels, whole, 1000);
  RegionLevels other{};
  uint32_t other_whole = 0;
  change.apply(ListServer::NEPTUN, other, other_whole, 21000);
  assert(other[3] == 2 && other_whole == 1UL << 3);
  other = {};
  other_whole = 0;
  change.apply(ListServer::NEPTUN, other, other_whole, 81000);
  assert(other[3] == 0 && other_whole == 0);
  // The same service ends its own alert at once.
  other[5] = 1;
  change.apply(ListServer::NEPTUN, other, other_whole, 101000);
  other = {};
  change.apply(ListServer::NEPTUN, other, other_whole, 121000);
  assert(other[5] == 0);

  // After a long break the known alerts are too old to come back.
  other[5] = 2;
  change.apply(ListServer::NEPTUN, other, other_whole, 141000);
  other = {};
  change.apply(ListServer::SIREN, other, other_whole, 141000 + 120000);
  assert(other[5] == 0);

  SirenRest rest;
  assert(rest.ready(0));
  rest.failed(0xFFFFFF00U);
  assert(!rest.ready(0xFFFFFF00U + 119999U) && rest.ready(0xFFFFFF00U + 120000U));
}

/// Age that the panel sees; the third text is the header Last-Modified.
int age(const char *age, const char *date, const char *modified, int64_t now) {
  AnswerAge answer;
  if (age != nullptr) answer.header("age", age);
  if (date != nullptr) answer.header("Date", date);
  if (modified != nullptr) answer.header("last-modified", modified);
  return answer.seconds(now);
}

void stale_answers() {
  const char *const date = "Thu, 31 Dec 2026 04:55:10 GMT";
  const char *const before = "Thu, 31 Dec 2026 04:55:05 GMT";
  const int64_t now = 1798692910;
  assert(http_date(date) == now);
  assert(http_date("Thu, 29 Feb 2024 00:00:00 GMT") == 1709164800);
  assert(http_date("Fri, 01 Jan 2027 00:00:00 GMT") == 1798761600);
  assert(http_date("Thu, 31 Xyz 2026 04:55:10 GMT") == 0 && http_date("5") == 0);
  // The headers that Kyiv Digital really sent.
  assert(age("4", date, before, now) == 5 && fresh_answer(5, 60));
  // Status 200 with an old copy: each header alone gives it away.
  assert(!fresh_answer(age("61", date, nullptr, now), 60));
  assert(!fresh_answer(age("0", date, "Thu, 31 Dec 2026 04:50:00 GMT", now), 60));
  // The date is frozen together with the copy: the panel's clock shows it.
  assert(!fresh_answer(age("0", date, before, now + 600), 60));
  // Without a clock the date of the answer is used.
  assert(age(nullptr, date, before, 0) == 5);
  // No header about the age: nothing proves that the answer is fresh.
  assert(!fresh_answer(age(nullptr, date, nullptr, now), 60));
  assert(!fresh_answer(age("soon", nullptr, nullptr, now), 60));
}

void damaged_gzip() {
  const uint8_t broken[20] = {0x1F, 0x8B, 8, 0xE0};
  assert(!gzip_frame(broken, sizeof(broken)).valid);
  uint8_t name[20] = {0x1F, 0x8B, 8, 8};
  std::fill(name + 4, name + 20, 'x');  // The name never ends.
  assert(!gzip_frame(name, sizeof(name)).valid);
  assert(!gzip_frame(name, 5).valid && !gzip_frame(nullptr, 100).valid);
}

}  // namespace

int main(int argc, char **argv) {
  assert(argc == 3);
  recorded_lists(argv[1], static_cast<uint32_t>(std::stoul(argv[2])));
  lists();
  kyiv_answers();
  kyiv_joined();
  server_changes();
  stale_answers();
  damaged_gzip();
  std::puts("ALERT_SOURCES_NATIVE=PASS recorded lists kyiv change gzip");
}
