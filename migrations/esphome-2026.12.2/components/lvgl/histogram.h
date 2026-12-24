#pragma once
#include <cstdint>
#include <cstddef>

namespace usp_lvgl_hist477 {

// Owner-task-only aggregate. Inclusive upper edges in milliseconds.
// The last bin is strictly greater than 256; maximum is measured exactly.
struct Histogram {
  static constexpr uint32_t edges[]{0,1,2,4,8,16,32,64,128,256};
  static constexpr size_t bins_count=11;
  static constexpr uint32_t limit=1000000;
  uint32_t bins[bins_count]{};
  uint32_t count{},maximum{};
  bool failed{};

  void observe(uint32_t elapsed) {
    if (failed || count>=limit) { failed=true; return; }
    size_t bin=0;
    while (bin<bins_count-1 && elapsed>edges[bin]) ++bin;
    ++bins[bin]; ++count;
    if (elapsed>maximum) maximum=elapsed;
  }

  // Return an inclusive conservative p95 upper bound (not an exact quantile).
  bool p95_upper(uint32_t &out) const {
    if (failed || !count) return false;
    const uint32_t rank=(95*count+99)/100;
    uint32_t sum=0;
    for(size_t i=0;i<bins_count;++i) {
      sum+=bins[i];
      if(sum>=rank) { out=i==bins_count-1 ? maximum : edges[i]; return true; }
    }
    return false;
  }
};

class Window {
 public:
  static constexpr uint32_t period_ms=60000;
  static constexpr uint32_t max_span_ms=65000;
  void begin(uint32_t now) { *this=Window{}; start_=now; active_=true; }
  void handler(uint32_t elapsed,bool render) {
    if(!active_) return;
    all.observe(elapsed);
    if(render) rendered.observe(elapsed);
  }
  void wait(uint32_t elapsed) { if(active_) initial_wait.observe(elapsed); }
  bool due(uint32_t now) const { return active_ && now-start_>=period_ms; }
  bool active() const { return active_; }
  uint32_t span(uint32_t now) const { return now-start_; }
  bool valid(uint32_t now) const {
    return due(now) && span(now)<=max_span_ms && all.count &&
           !all.failed && !rendered.failed && !initial_wait.failed;
  }
  Histogram all{},rendered{},initial_wait{};
 private:
  uint32_t start_{};
  bool active_{};
};
}
