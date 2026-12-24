#include "usp_ai_quota466.h"

#include <cassert>
#include <cstring>
#include <limits>

using namespace usp_ai_quota466;

int main() {
  Store s;
  constexpr int32_t now = 1800000000;
  assert(quality(s.get(0, 0), now) == Quality::MISSING);
  assert(view(s.get(0, 0), now, 2).bar == -1);
  assert(s.update(0, 0, 74.5f, now - 30, now + 3600, 300, now));
  assert(s.get(0, 0).remaining == 74.5f);
  assert(view(s.get(0, 0), now, 2).bar == 75);
  assert(std::strstr(view(s.get(0, 0), now, 2).value, "74.5%"));
  assert(!s.update(0, 0, 100, now - 30, now + 3600, 300, now));
  assert(!s.update(0, 0, 100, now - 31, now + 3600, 300, now));
  assert(s.get(0, 0).remaining == 74.5f);
  assert(!s.update(0, 0, 101, now, 0, 300, now));
  assert(!s.update(0, 0, -1, now, 0, 300, now));
  assert(!s.update(0, 0, std::numeric_limits<float>::quiet_NaN(), now, 0, 300, now));
  assert(!s.update(0, 0, std::numeric_limits<float>::infinity(), now, 0, 300, now));
  assert(!s.update(-1, 0, 50, now, 0, 300, now));
  assert(!s.update(4, 0, 50, now, 0, 300, now));
  assert(!s.update(0, 2, 50, now, 0, 300, now));
  assert(!s.update(0, -1, 50, now, 0, 300, now));
  assert(!s.update(0, 0, 50, now, 0, 0, now));
  assert(!s.update(0, 0, 50, now, 0, 527041, now));
  assert(!s.update(0, 0, 50, now, -1, 300, now));
  assert(!s.update(0, 0, 50, now, now - 1, 300, now));
  assert(!s.update(0, 0, 50, now, now + 18301, 300, now));
  assert(!s.update(0, 0, 50, now + 31, 0, 300, now));
  assert(!s.update(0, 0, 50, now - 901, 0, 300, now));
  assert(!s.update(0, 0, 50, now, 0, 300, 0));
  assert(quality(s.get(0, 0), 0) == Quality::CLOCK);
  assert(quality(s.get(0, 0), now - 61) == Quality::CLOCK);
  assert(quality(s.get(0, 0), now + 870) == Quality::LIVE);
  assert(quality(s.get(0, 0), now + 871) == Quality::STALE);
  assert(view(s.get(0, 0), now + 871, 2).bar == -1);
  assert(quality(s.get(0, 0), now + 3600) == Quality::RESET_PENDING);
  assert(view(s.get(0, 0), now + 3600, 2).bar == -1);
  assert(std::strstr(view(s.get(0, 0), now + 3600, 2).value, "74.5%"));
  assert(s.update(0, 0, 100, now + 3600, 0, 300, now + 3600));
  assert(view(s.get(0, 0), now + 3600, 2).bar == 100);
  assert(s.update(0, 1, 0, now, 0, 10080, now));
  assert(view(s.get(0, 1), now, 2).color == 0xF87171);
  for (int p = 1; p < PROVIDERS; ++p) {
    for (int w = 0; w < WINDOWS; ++w) {
      assert(s.update(p, w, static_cast<float>(p * 10 + w), now, 0, 10080, now));
      assert(s.get(p, w).remaining == p * 10 + w);
      for (unsigned lang = 0; lang < 4; ++lang) {
        auto result = view(s.get(p, w), now, lang);
        assert(result.bar == p * 10 + w);
        assert(std::strchr(result.value, '%'));
      }
    }
  }
}
