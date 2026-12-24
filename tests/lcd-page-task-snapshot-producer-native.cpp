// Future LVGL task-only model. NOT deployed on physical ESP32.
#include <array>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <limits>

class TaskSnapshot {
 public:
  static constexpr uint32_t kCountLimit = uint32_t{1} << 24;
  static constexpr uint32_t kEpochLimit = kCountLimit - 1;
  explicit TaskSnapshot(uint32_t count = 0, uint32_t epoch = 0)
      : count_(count > kCountLimit ? kCountLimit : count),
        epoch_(epoch > kEpochLimit ? kEpochLimit : epoch),
        exhausted_(count >= kCountLimit || epoch >= kEpochLimit) {}

  void show(std::size_t index, bool valid = true) noexcept {
    if (!valid) return;
    if (!seen_) {
      seen_ = true;
      last_ = index;
      return;
    }
    if (last_ == index) return;
    last_ = index;
    if (count_ < kCountLimit) ++count_;
    if (epoch_ < kEpochLimit) ++epoch_;
    if (count_ >= kCountLimit || epoch_ >= kEpochLimit) exhausted_ = true;
  }

  std::array<char, 48> formatted_snapshot() const noexcept {
    std::array<char, 48> out{};
    const int len = std::snprintf(out.data(), out.size(), "v1:%u:%u:%u",
                                  epoch_, count_, exhausted_ ? 1U : 0U);
    assert(len > 0 && static_cast<std::size_t>(len) < out.size());
    return out;
  }

  uint32_t count() const noexcept { return count_; }
  uint32_t epoch() const noexcept { return epoch_; }
  bool exhausted() const noexcept { return exhausted_; }
 private:
  std::size_t last_{0};
  uint32_t count_{0};
  uint32_t epoch_{0};
  bool seen_{false};
  bool exhausted_{false};
};

int main() {
  TaskSnapshot state;
  state.show(0);
  assert(state.count() == 0 && state.epoch() == 0);
  assert(state.formatted_snapshot()[0] == 'v');
  state.show(2);
  assert(state.count() == 1 && state.epoch() == 1);
  state.show(0);
  assert(state.count() == 2 && state.epoch() == 2);
  state.show(0);
  assert(state.count() == 2);
  std::printf("SNAPSHOT_NORMAL %s\n", state.formatted_snapshot().data());
  state.show(5, false);
  assert(state.count() == 2 && state.epoch() == 2);
  TaskSnapshot count_limit(TaskSnapshot::kCountLimit - 1, 7);
  count_limit.show(0);
  count_limit.show(1);
  assert(count_limit.count() == TaskSnapshot::kCountLimit);
  assert(count_limit.exhausted());
  std::printf("SNAPSHOT_COUNT_SATURATED %s\n",
              count_limit.formatted_snapshot().data());
  count_limit.show(2);
  assert(count_limit.count() == TaskSnapshot::kCountLimit);
  TaskSnapshot epoch_limit(1, TaskSnapshot::kEpochLimit - 1);
  epoch_limit.show(0);
  epoch_limit.show(1);
  assert(epoch_limit.exhausted() && epoch_limit.epoch() ==
         TaskSnapshot::kEpochLimit);
  std::printf("SNAPSHOT_GENERATION_SATURATED %s\n",
              epoch_limit.formatted_snapshot().data());
  // Initial boundary values must fail closed, even before a page request.
  TaskSnapshot initial_count_limit(TaskSnapshot::kCountLimit, 2);
  assert(initial_count_limit.exhausted());
  assert(initial_count_limit.count() == TaskSnapshot::kCountLimit);
  TaskSnapshot initial_epoch_limit(2, TaskSnapshot::kEpochLimit);
  assert(initial_epoch_limit.exhausted());
  assert(initial_epoch_limit.epoch() == TaskSnapshot::kEpochLimit);
  TaskSnapshot beyond_count(TaskSnapshot::kCountLimit + 1, 2);
  assert(beyond_count.exhausted());
  assert(beyond_count.count() == TaskSnapshot::kCountLimit);
  TaskSnapshot beyond_both(std::numeric_limits<uint32_t>::max(),
                           std::numeric_limits<uint32_t>::max());
  assert(beyond_both.exhausted());
  assert(beyond_both.count() == TaskSnapshot::kCountLimit);
  assert(beyond_both.epoch() == TaskSnapshot::kEpochLimit);
  TaskSnapshot empty;
  assert(!empty.exhausted() && empty.count() == 0 && empty.epoch() == 0);
  initial_count_limit.show(0);
  initial_count_limit.show(3);
  assert(initial_count_limit.exhausted());
  assert(initial_count_limit.count() == TaskSnapshot::kCountLimit);
  assert(initial_count_limit.epoch() == 3);
  assert(initial_count_limit.formatted_snapshot()[0] == 'v');
  assert(initial_epoch_limit.formatted_snapshot()[0] == 'v');
  std::puts("CONSTRUCTOR_BOUNDARIES=PASS cases=8");
  std::puts("FUTURE_TASK_SNAPSHOT_PRODUCER_MODEL=PASS");
  return 0;
}
