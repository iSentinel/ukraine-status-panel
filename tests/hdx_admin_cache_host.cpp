// Exercise native dashboard invalidation and bounded fullscreen initialization.
#include "usp_dashboard_map_renderer.h"
#include "usp_map_cache_renderer_qr428.h"
#include <fstream>
#include <iterator>
#include <numeric>
#include <stdexcept>
#include <vector>

using Bytes = std::vector<uint8_t>;
using Frame = std::vector<uint16_t>;

static void require(bool ok) {
  if (!ok) throw std::runtime_error("Native renderer cache mismatch");
}

static Bytes load(const char *path, size_t expected) {
  std::ifstream input(path, std::ios::binary);
  Bytes bytes(std::istreambuf_iterator<char>(input), {});
  require(bytes.size() == expected);
  return bytes;
}

template <size_t N>
static void verify(const Frame &frame, const Bytes &oracle, const uint16_t (&colors)[N]) {
  for (size_t i = 0; i < oracle.size(); ++i)
    require(oracle[i] < N && frame[i] == colors[oracle[i]]);
}

static void dashboard(const Bytes &oracle) {
  Frame frame(oracle.size());
  usp_dashboard_map_renderer::Renderer renderer(frame.data());
  uint16_t palette[usp_dashboard_map_renderer::COLOR_COUNT]{};
  std::iota(std::begin(palette), std::end(palette), 0);
  usp_dashboard_map_renderer::DirtyArea dirty{};
  require(renderer.update(palette, &dirty) && dirty.full);
  verify(frame, oracle, palette);
  require(!renderer.update(palette, &dirty) && !dirty.changed);
  for (size_t id = 1; id < std::size(palette); ++id) {
    palette[id] += 100;
    require(renderer.update(palette, &dirty) && dirty.changed && !dirty.full);
    for (size_t i = 0; i < oracle.size(); ++i) {
      if (oracle[i] != id) continue;
      auto x = i % hdx_dashboard::WIDTH, y = i / hdx_dashboard::WIDTH;
      require(x >= dirty.x1 && x <= dirty.x2 && y >= dirty.y1 && y <= dirty.y2);
    }
    verify(frame, oracle, palette);
  }
  ++palette[0];
  require(renderer.update(palette, &dirty) && dirty.full);
  verify(frame, oracle, palette);
}

static void fullscreen(const Bytes &oracle) {
  Frame frame(oracle.size());
  usp_map_cache::Renderer renderer(frame.data());
  uint16_t palette[usp_map_cache::COLOR_COUNT]{};
  std::iota(std::begin(palette), std::end(palette), 0);
  require(renderer.cold_begin(palette));
  require(!renderer.cold_step(0) && renderer.cold_step_pixels() == 0);
  require(!renderer.cold_step(128) && renderer.cold_step_pixels() == 128);
  ++palette[29];
  require(renderer.cold_begin(palette));
  size_t calls = 0;
  while (!renderer.ready()) {
    require(++calls < 10000 && renderer.cold_pending());
    renderer.cold_step(511);
    require(renderer.cold_step_pixels() <= 511);
  }
  require(renderer.same_colors(palette) && !renderer.cold_pending());
  verify(frame, oracle, palette);
  require(!renderer.update(palette));
  for (size_t id = 1; id < std::size(palette); ++id) {
    palette[id] += 100;
    require(renderer.update(palette));
    verify(frame, oracle, palette);
  }
  ++palette[0];
  require(renderer.update(palette));
  verify(frame, oracle, palette);
}

int main(int argc, char **argv) {
  if (argc != 3) return 2;
  dashboard(load(argv[1], hdx_dashboard::WIDTH * hdx_dashboard::HEIGHT));
  fullscreen(load(argv[2], hdx_fullscreen::WIDTH * hdx_fullscreen::HEIGHT));
}
