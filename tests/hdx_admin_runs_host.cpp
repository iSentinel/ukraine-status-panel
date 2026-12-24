// Host check for the offline administrative map resources.
#include ASSET_HEADER
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <vector>

namespace data = ASSET_NAMESPACE;
using namespace usp_map_render_primitives;
constexpr size_t pixels = data::WIDTH * data::HEIGHT;
constexpr size_t labels = std::size(data::STARTS) - 2;
using Frame = std::vector<uint16_t>;

static void require(bool condition) {
  if (!condition) throw std::runtime_error("Map resource check failed");
}

static void paint(Frame &frame, unsigned label, uint16_t color) {
  paint_label(frame.data(), data::STARTS, data::RUNS, pixels, label, color);
}

static void full(Frame &frame) {
  std::fill(frame.begin(), frame.end(), 0);
  for (unsigned id = 1; id <= labels; ++id) paint(frame, id, id);
}

static void bounds() {
  require(data::STARTS[0] == 0 && data::STARTS[1] == 0);
  require(data::STARTS[labels + 1] == std::size(data::RUNS));
  for (unsigned id = 1; id <= labels; ++id) {
    require(data::STARTS[id] < data::STARTS[id + 1]);
    uint32_t end = 0;
    for (auto i = data::STARTS[id]; i < data::STARTS[id + 1]; ++i) {
      const auto &r = data::RUNS[i];
      RunSpan span{};
      require(resolve_run_span(r.offset, r.length, pixels, span));
      require(span.first >= end);
      end = span.last + 1;
    }
  }
}

static void verify(const char *path) {
  std::ifstream file(path, std::ios::binary);
  require(file.good() && labels == 29);
  std::vector<uint8_t> oracle(std::istreambuf_iterator<char>(file), {});
  require(oracle.size() == pixels);
  Frame frame(pixels);
  full(frame);
  require(std::equal(frame.begin(), frame.end(), oracle.begin()));
  for (unsigned id = 1; id <= labels; ++id) {
    paint(frame, id, 0xfffe);
    for (size_t i = 0; i < pixels; ++i)
      require(frame[i] == (oracle[i] == id ? 0xfffe : oracle[i]));
    paint(frame, id, id);
  }
  require(std::equal(frame.begin(), frame.end(), oracle.begin()));
}

template <typename Function>
static std::array<long long, 2> measure(Function action, Frame &frame) {
  using Clock = std::chrono::steady_clock;
  std::array<long long, 101> samples{};
  for (size_t i = 0; i < samples.size(); ++i) {
    const auto start = Clock::now();
    action(i);
    // The host compiler must keep every measured write to the framebuffer.
    asm volatile("" : : "r"(frame.data()) : "memory");
    samples[i] = std::chrono::duration_cast<std::chrono::nanoseconds>(
        Clock::now() - start).count();
  }
  std::sort(samples.begin(), samples.end());
  return {samples[50], samples[95]};
}

int main(int argc, char **argv) {
  if (argc != 2 && argc != 3) return 2;
  bounds();
  if (argc == 3) verify(argv[2]);
  const int id = std::stoi(argv[1]);
  require(id > 0 && static_cast<size_t>(id) <= labels);
  Frame frame(pixels);
  full(frame);
  const auto first = measure([&](size_t) { full(frame); }, frame);
  const auto region = measure([&](size_t i) { paint(frame, id, i + 100); }, frame);
  std::printf("{\"table_bytes\":%zu,\"runs\":%zu,\"label_count\":%zu,"
              "\"full_ns_p50_p95\":[%lld,%lld],\"region_ns_p50_p95\":[%lld,%lld]}\n",
              sizeof(data::RUNS) + sizeof(data::STARTS), std::size(data::RUNS),
              labels, first[0], first[1], region[0], region[1]);
}
