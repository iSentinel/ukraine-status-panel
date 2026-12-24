#pragma once
// Experimental same-task orchestration. Not included in firmware.
#include "heap-scope.h"
#include "memory-page-gate.h"

namespace usp_memory_window {
enum class CombinedStatus {
  Reviewable, InvalidBudget, InvalidPageBefore, InvalidPageAfter,
  ContextChanged, InvalidClock, OverBudget, InvalidHeap
};

struct Combined {
  CombinedStatus status{CombinedStatus::InvalidBudget};
  usp_heap_scope::Snapshot snapshot{};
  bool captured{};
};

template <typename Provider, typename PageReader>
Combined capture_checked(Provider &provider, PageReader &page,
                         uint64_t budget_us) {
  if (!budget_us)
    return {};
  const auto before = page();
  if (!before.valid)
    return {CombinedStatus::InvalidPageBefore, {}, false};
  auto snapshot = usp_heap_scope::capture(provider);
  const auto after = page();
  if (!after.valid)
    return {CombinedStatus::InvalidPageAfter, snapshot, true};
  if (!same_context(before, after) ||
      snapshot.before.page_generation != before.epoch ||
      snapshot.after.page_generation != after.epoch)
    return {CombinedStatus::ContextChanged, snapshot, true};
  switch (usp_heap_scope::validate(snapshot, budget_us)) {
    case Result::Reviewable:
      return {CombinedStatus::Reviewable, snapshot, true};
    case Result::InvalidClock:
      return {CombinedStatus::InvalidClock, snapshot, true};
    case Result::OverBudget:
      return {CombinedStatus::OverBudget, snapshot, true};
    case Result::InvalidHeap:
      return {CombinedStatus::InvalidHeap, snapshot, true};
    case Result::ContextChanged:
      return {CombinedStatus::ContextChanged, snapshot, true};
  }
  return {CombinedStatus::ContextChanged, snapshot, true};
}
static_assert(std::is_trivially_copyable<Combined>::value);
}  // namespace usp_memory_window
