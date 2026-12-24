// Standalone host-only concept. Not integrated into physical firmware.
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <type_traits>

class LogicalPageRequestCounter {
 public:
  static constexpr uint32_t kMaxExactFloatInteger = 1u << 24;

  explicit LogicalPageRequestCounter(uint32_t start = 0)
      : count_(start > kMaxExactFloatInteger ? kMaxExactFloatInteger : start) {}

  void accepted_page_load(std::size_t page, bool valid = true) noexcept {
    if (!valid)
      return;
    if (!seen_) {
      seen_ = true;
      last_page_ = page;
      return;
    }
    if (page != last_page_) {
      last_page_ = page;
      if (count_ < kMaxExactFloatInteger)
        ++count_;
    }
  }

  uint32_t count() const noexcept { return count_; }
  bool exhausted() const noexcept { return count_ == kMaxExactFloatInteger; }
  std::size_t last_page() const noexcept { return last_page_; }

 private:
  bool seen_{false};
  std::size_t last_page_{0};
  uint32_t count_{0};
};

int main() {
  static_assert(std::is_trivially_copyable<LogicalPageRequestCounter>::value,
                "Counter must not own dynamic allocations");
  LogicalPageRequestCounter counter;
  counter.accepted_page_load(0);
  assert(counter.count() == 0);  // Initial baseline is not a transition.
  counter.accepted_page_load(0);
  assert(counter.count() == 0);  // Repeated same-page load.
  counter.accepted_page_load(3);
  assert(counter.count() == 1);  // Direct page change.
  counter.accepted_page_load(3);
  assert(counter.count() == 1);  // Repeated same-page request.
  std::size_t page = 4;  // Navigation modified current_page_ first.
  counter.accepted_page_load(page);
  assert(counter.count() == 2 && counter.last_page() == 4);
  page = 3;  // Navigation modified current_page_ first.
  counter.accepted_page_load(page);
  assert(counter.count() == 3 && counter.last_page() == 3);
  counter.accepted_page_load(0);
  assert(counter.count() == 4);  // Back to original page still counts.
  counter.accepted_page_load(7, false);
  assert(counter.count() == 4 && counter.last_page() == 0);
  LogicalPageRequestCounter quick;
  quick.accepted_page_load(0);
  quick.accepted_page_load(2);
  quick.accepted_page_load(0);
  assert(quick.count() == 2 && quick.last_page() == 0);
  const uint32_t max = LogicalPageRequestCounter::kMaxExactFloatInteger;
  LogicalPageRequestCounter saturated(max - 1);
  saturated.accepted_page_load(0);
  assert(saturated.count() == max - 1);
  saturated.accepted_page_load(1);
  assert(saturated.count() == max);
  saturated.accepted_page_load(2);
  assert(saturated.count() == max);  // Saturation, never wrap.
  assert(saturated.exhausted());  // Explicit fail-closed quality signal.
  LogicalPageRequestCounter excessive(std::numeric_limits<uint32_t>::max());
  assert(excessive.exhausted() && excessive.count() == max);
  assert(static_cast<float>(max + 1) == static_cast<float>(max));
  assert(static_cast<float>(max - 1) != static_cast<float>(max));
  std::puts("LCD_PAGE_TRANSITION_TOTAL_HOST_MODEL=PASS cases=14");
  return 0;
}
