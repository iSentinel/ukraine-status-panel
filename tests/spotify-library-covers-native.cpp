// Checks covers of the Library window: which cover is chosen, how it is made
// smaller, and in what order covers are loaded. Nothing reaches Spotify.
#include "library_covers.h"
#include <cassert>
#include <iostream>
#include <string>
#include <vector>

namespace lists = usp_spotify_library_lists;
namespace covers = usp_spotify_library_covers;
namespace decode = usp_spotify_artwork_decode;

namespace {

/** Stands in for the network: remembers addresses and answers as told. */
struct FakeTransport {
  struct Result {
    int status{200};
    size_t size{10};
    bool attempted{true}, complete{true}, cancelled{false};
  } answer;
  std::vector<std::string> urls;
  Result perform(const usp_spotify_artwork::Request &request, uint8_t *, size_t,
                 bool (*)(void *), void *) {
    urls.emplace_back(request.url.data());
    return answer;
  }
};

/** Stands in for the JPEG decoder: a 300 x 300 picture of one colour. */
struct FakeDecoder {
  decode::Result result{decode::Result::OK};
  decode::Result decode(const uint8_t *, size_t, void *, uint16_t *pixels, size_t count,
                        decode::Image &image, bool (*)(void *), void *) {
    std::fill(pixels, pixels + count, uint16_t(0xF81F));
    image = {300, 300};
    return result;
  }
};

bool allowed(void *flag) { return *static_cast<bool *>(flag); }

/** A list of `count` rows whose covers are named prefix0, prefix1, ... */
lists::List make_list(lists::CoverUrls *urls, const std::string &prefix, int count) {
  std::string json = R"({"items":[)";
  for (int i = 0; i < count; ++i) {
    const auto id = prefix + std::to_string(i);
    json += std::string(i ? "," : "") + R"({"name":"N","uri":"spotify:playlist:)" + id +
        R"(","images":[{"url":"https://i.scdn.co/image/)" + id + R"(","width":null}]})";
  }
  JsonDocument document;
  assert(deserializeJson(document, json + "]}") == DeserializationError::Ok);
  lists::List list;
  assert(lists::parse_playlists(document.as<JsonObjectConst>(), &list, urls));
  return list;
}

std::string chosen(const char *json) {
  JsonDocument document;
  assert(deserializeJson(document, json) == DeserializationError::Ok);
  return std::string(lists::detail::cover_url(document.as<JsonArrayConst>()));
}

void choose_cover() {
  assert(chosen("[]").empty() && chosen("null").empty());
  assert(chosen(R"([{"url":"https://i.scdn.co/image/a640","width":640},
      {"url":"https://i.scdn.co/image/a300","width":300},
      {"url":"https://i.scdn.co/image/a64","width":64}])") == "https://i.scdn.co/image/a300");
  assert(chosen(R"([{"url":"https://mosaic.scdn.co/60/a","width":60},
      {"url":"https://mosaic.scdn.co/300/a","width":300}])") == "https://mosaic.scdn.co/300/a");
  assert(chosen(R"([{"url":"https://image-cdn-ak.spotifycdn.com/image/x","width":null}])") ==
         "https://image-cdn-ak.spotifycdn.com/image/x");
  // The WebP form of a cover is replaced by the JPEG form of the same cover.
  char webp[] = "https://image-cdn-fa.spotifycdn.com/image/ab67706c0000d72c3a4f";
  lists::detail::prefer_jpeg(webp);
  assert(std::string(webp) == "https://image-cdn-fa.spotifycdn.com/image/ab67706c0000da843a4f");
  char other[] = "https://i.scdn.co/image/ab67616d0000d72c";
  lists::detail::prefer_jpeg(other);
  assert(std::string(other) == "https://i.scdn.co/image/ab67616d0000d72c");
  for (const char *bad : {"https://mosaic.scdn.co/a", "https://mosaic.scdn.co/300/../a",
       "https://image-cdn-ak.spotifycdn.com.evil/image/x", "http://mosaic.scdn.co/300/a"})
    assert(!usp_spotify_artwork::allowed_url(bad));
}

void shrink_picture() {
  std::vector<uint16_t> source(300 * 200, 0x07E0);
  std::vector<uint16_t> output(covers::PICTURE_BYTES / 2);
  auto *bytes = reinterpret_cast<uint8_t *>(output.data());
  assert(covers::shrink(source.data(), 300, 200, bytes));
  assert(output[0] == 0x07E0 && output[covers::EDGE * covers::EDGE - 1] == 0x07E0);
  const uint8_t *opacity = bytes + covers::COLOR_BYTES;
  const size_t last = covers::EDGE * covers::EDGE - 1;
  // Corners are see-through and all four are the same; the middle is solid.
  assert(opacity[0] == 0 && opacity[last] == 0 && opacity[covers::EDGE - 1] == 0);
  for (size_t i = 0; i <= last; ++i) assert(opacity[i] == opacity[last - i]);
  assert(opacity[covers::EDGE / 2] == 255 && opacity[last / 2] == 255);
  assert(!covers::shrink(source.data(), 300, 40, bytes));  // too small: keep the letter
}

/** Load everything that can be loaded; returns the slots in order. */
std::vector<int> drain(covers::Loader &loader, FakeTransport &transport, bool open = true) {
  FakeDecoder decoder;
  std::vector<int> slots;
  for (int i = 0; i < 40; ++i) {
    loader.step(transport, decoder, allowed, &open);
    loader.take([&](const covers::Picture &picture) {
      assert(picture.key != 0 && picture.bytes != nullptr);
      slots.push_back(picture.slot);
    });
  }
  return slots;
}

void load_order() {
  static covers::Loader loader;
  FakeTransport transport;
  FakeDecoder decoder;
  loader.select(make_list(loader.urls(), "a", 8));
  bool go = false;
  loader.step(transport, decoder, allowed, &go);  // the user is pressing buttons
  assert(transport.urls.empty());
  go = true;
  loader.step(transport, decoder, allowed, &go);
  loader.step(transport, decoder, allowed, &go);  // the first cover was not taken yet
  assert(transport.urls.size() == 1 && transport.urls[0] == "https://i.scdn.co/image/a0");
  assert(drain(loader, transport).size() == 8 && transport.urls.size() == 8);
  loader.select(make_list(loader.urls(), "b", 8));  // the other tab
  assert(drain(loader, transport).size() == 8 && transport.urls.size() == 16);
  loader.select(make_list(loader.urls(), "a", 8));  // back: nothing is loaded again
  assert(drain(loader, transport).empty() && transport.urls.size() == 16);
  loader.select(make_list(loader.urls(), "c", 8));  // replaces only "b", which is not shown
  const auto slots = drain(loader, transport);
  assert(slots.size() == 8);
}

void failures() {
  static covers::Loader loader;
  FakeTransport transport;
  loader.select(make_list(loader.urls(), "f", 1));
  transport.answer.attempted = transport.answer.complete = false;  // network is busy
  assert(drain(loader, transport).empty() && transport.urls.size() == 40);
  transport.urls.clear();
  transport.answer.attempted = true;
  transport.answer.status = 500;  // a few tries, then the letter stays
  assert(drain(loader, transport).empty() && transport.urls.size() == covers::MAX_ATTEMPTS);
  loader.select(make_list(loader.urls(), "f", 1));
  transport.urls.clear();
  transport.answer.status = 404;  // no such cover: one try
  assert(drain(loader, transport).empty() && transport.urls.size() == 1);
  loader.select(make_list(loader.urls(), "f", 1));
  transport.urls.clear();
  transport.answer.status = 200;  // refused by its headers: one try
  transport.answer.size = 0;
  assert(drain(loader, transport).empty() && transport.urls.size() == 1);
}

void letters() {
  const char *cases[][2] = {{"rock", "R"}, {"Джаз", "Д"}, {"їжак", "Ї"}, {"ёлка", "Ё"},
      {"ґанок", "Ґ"}, {"90s", "9"}, {"🎵 Mix", "M"}, {"«Дім»", "Д"}, {"!!!", ""}, {"", ""}};
  for (const auto &item : cases) {
    char out[3];
    lists::first_letter(item[0], out);
    assert(std::string(out) == item[1]);
  }
}

}  // namespace

int main() {
  choose_cover();
  shrink_picture();
  load_order();
  failures();
  letters();
  std::cout << "SPOTIFY_LIBRARY_COVERS=PASS choose shrink order failures letters\n";
  return 0;
}
