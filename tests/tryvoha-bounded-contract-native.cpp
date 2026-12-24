// Source-only native fixtures; does not use network or ESP32 firmware.
#include "tryvoha_bounded_contract.h"
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <limits>

using namespace usp_future_tryvoha;

constexpr int64_t NOW = 1794042000LL;

void city_oblast_independent() {
  Builder b;
  Snapshot frame;
  assert(b.begin(2, NOW - 2, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.add(14, YELLOW, WHOLE));
  assert(b.commit(frame, 100));
  assert(frame.valid && frame.observed == 2);
  assert(frame.levels[25] == RED && frame.whole[25] == RED);
  const auto oblast = static_cast<std::size_t>(region_slot(14));
  assert(frame.levels[oblast] == YELLOW);
  assert(frame.whole[oblast] == YELLOW);
  assert(region_slot(KYIV_CITY) != region_slot(14));
}

void partial_mixed() {
  Builder b;
  Snapshot frame;
  assert(b.begin(3, NOW, NOW));
  assert(b.add(14, RED, WHOLE));
  assert(b.add(14, YELLOW, PARTIAL));
  assert(b.add(14, YELLOW, PARTIAL));
  assert(b.commit(frame, 200));
  const auto index = static_cast<std::size_t>(region_slot(14));
  assert(frame.levels[index] == (RED | YELLOW));
  assert(frame.whole[index] == RED);
  assert(frame.observed == 3);
}

void atomic_malformed_batch() {
  Builder b;
  Snapshot accepted;
  accepted.valid = true;
  accepted.levels[25] = RED;
  accepted.received_ms = 500;
  assert(b.begin(2, NOW, NOW));
  assert(b.add(KYIV_CITY, YELLOW, WHOLE));
  assert(!b.add(INVALID_REGION, RED, WHOLE));
  assert(!b.commit(accepted, 800));
  assert(accepted.valid && accepted.levels[25] == RED);
  assert(accepted.received_ms == 500);
  assert(b.begin(1, NOW, NOW));
  assert(!b.add(65535, RED, WHOLE));
  assert(!b.commit(accepted, 850));
  assert(accepted.levels[25] == RED);
}

void strict_levels_and_scopes() {
  for (uint8_t level : {uint8_t(0), uint8_t(3), uint8_t(255)}) {
    Builder b;
    Snapshot frame;
    assert(b.begin(1, NOW, NOW));
    assert(!b.add(KYIV_CITY, level, WHOLE));
    assert(!b.commit(frame, 10));
  }
  Builder b;
  Snapshot frame;
  assert(b.begin(1, NOW, NOW));
  assert(!b.add(KYIV_CITY, RED, 0));
  assert(!b.commit(frame, 10));
}

void count_limits() {
  Builder b;
  Snapshot accepted;
  accepted.valid = true;
  accepted.levels[25] = RED;
  assert(!b.begin(MAX_ALERTS + 1, NOW, NOW));
  assert(!b.commit(accepted, 8));
  assert(b.begin(2, NOW, NOW));
  assert(b.add(14, YELLOW, PARTIAL));
  assert(!b.commit(accepted, 9));
  assert(accepted.levels[25] == RED);
  assert(b.begin(1, NOW, NOW));
  assert(b.add(14, RED, WHOLE));
  assert(!b.add(KYIV_CITY, YELLOW, WHOLE));
  assert(!b.commit(accepted, 11));
}

void empty_snapshot_only_if_valid() {
  Builder b;
  Snapshot frame;
  frame.valid = true;
  frame.levels[25] = RED;
  assert(b.begin(0, NOW, NOW));
  assert(b.commit(frame, 110));
  assert(frame.valid && frame.observed == 0);
  assert(frame.levels[25] == RED);
  assert(!b.commit(frame, 111));
  assert(frame.levels[25] == RED);
}

void update_time_limits() {
  Builder b;
  Snapshot accepted;
  accepted.valid = true;
  accepted.levels[25] = RED;
  assert(!b.begin(0, NOW - 181, NOW));
  assert(!b.commit(accepted, 10));
  assert(!b.begin(0, NOW + 31, NOW));
  assert(!b.begin(0, -1, NOW));
  assert(!b.begin(0, NOW, 0));
  assert(accepted.levels[25] == RED);
  assert(b.begin(0, NOW - 180, NOW));
  assert(b.commit(accepted, 20));
  assert(b.begin(0, NOW + 30, NOW));
  assert(b.commit(accepted, 30));
}

void wrap_and_stale() {
  Builder b;
  Snapshot frame;
  assert(b.begin(1, NOW, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  const uint32_t start = std::numeric_limits<uint32_t>::max() - 50U;
  assert(b.commit(frame, start));
  assert(fresh(frame, 50));
  assert(!fresh(frame, start + FRESH_MS));
  // A timed-out frame retains the last accepted alert.
  assert(frame.levels[25] == RED);
}

void recovered_after_bad_response() {
  Builder b;
  Snapshot frame;
  assert(b.begin(1, NOW, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.commit(frame, 10));
  assert(b.begin(1, NOW, NOW));
  assert(!b.add(KYIV_CITY, 0, WHOLE));
  assert(!b.commit(frame, 20));
  assert(frame.levels[25] == RED);
  assert(b.begin(1, NOW + 1, NOW + 1));
  assert(b.add(KYIV_CITY, YELLOW, PARTIAL));
  assert(b.commit(frame, 30));
  assert(frame.levels[25] == (RED | YELLOW));
  assert(frame.whole[25] == RED);
}

void reordering_is_stable() {
  Builder a, b;
  Snapshot first, second;
  assert(a.begin(2, NOW, NOW));
  assert(a.add(14, RED, WHOLE));
  assert(a.add(14, YELLOW, PARTIAL));
  assert(a.commit(first, 300));
  assert(b.begin(2, NOW, NOW));
  assert(b.add(14, YELLOW, PARTIAL));
  assert(b.add(14, RED, WHOLE));
  assert(b.commit(second, 300));
  assert(first.levels == second.levels);
  assert(first.whole == second.whole);
}

void diagnostic_quality_never_erases_alert() {
  Snapshot frame;
  auto unavailable = evaluate(frame, false, 100);
  assert(unavailable.quality == Quality::NO_DATA);
  assert(!unavailable.has_snapshot);
  Builder b;
  assert(b.begin(1, NOW, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.commit(frame, 100));
  auto live = evaluate(frame, true, 101);
  assert(live.quality == Quality::FRESH);
  assert(live.has_snapshot && live.last_good_age_ms == 1);
  auto grace = evaluate(frame, false, 150);
  assert(grace.quality == Quality::GRACE);
  assert(grace.last_source_update_s == NOW);
  auto stale = evaluate(frame, false, 100 + FRESH_MS);
  assert(stale.quality == Quality::STALE);
  assert(frame.levels[25] == RED);
  assert(evaluate(frame, true, 100 + FRESH_MS).quality == Quality::STALE);
  assert(std::strcmp(live.source_name, "tryvoha") == 0);
}

void region_card_never_merges_kyiv() {
  Snapshot frame;
  auto unknown_before = select_region(frame, KYIV_CITY, false, 100);
  assert(unknown_before.supported && !unknown_before.has_snapshot);
  assert(unknown_before.quality == Quality::NO_DATA);
  Builder b;
  assert(b.begin(2, NOW, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.add(14, YELLOW, PARTIAL));
  assert(b.commit(frame, 100));
  const auto city = select_region(frame, KYIV_CITY, true, 101);
  const auto oblast = select_region(frame, 14, true, 101);
  assert(city.has_snapshot && city.alert_bits == RED);
  assert(city.whole_bits == RED && city.quality == Quality::FRESH);
  assert(oblast.has_snapshot && oblast.alert_bits == YELLOW);
  assert(oblast.whole_bits == 0);
  assert(!select_region(frame, 9999, true, 101).supported);
  const auto stale = select_region(frame, KYIV_CITY, false, 100 + FRESH_MS);
  assert(stale.quality == Quality::STALE && stale.alert_bits == RED);
  assert(stale.has_snapshot && stale.last_good_age_ms == FRESH_MS);
}


void calm_requires_fresh_verified_snapshot() {
  Snapshot none;
  assert(!confirmed_clear(select_region(none, 14, true, 5)));
  Builder b;
  assert(b.begin(0, NOW, NOW));
  assert(b.commit(none, 100));
  // A syntactically complete empty list is not a verified national feed.
  assert(!none.full_coverage_verified);
  assert(!confirmed_clear(select_region(none, 14, true, 101)));
  // Positive proof uses a synthetic verifier result, not live authority.
  Snapshot verified = none;
  verified.full_coverage_verified = true;
  assert(confirmed_clear(select_region(verified, 14, true, 101)));
  assert(!confirmed_clear(select_region(none, 14, false, 101)));
  assert(!confirmed_clear(select_region(none, 14, true, 100 + FRESH_MS)));
  assert(!confirmed_clear(select_region(none, INVALID_REGION, true, 101)));
  assert(b.begin(1, NOW + 1, NOW + 1));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.commit(none, 200));
  assert(!confirmed_clear(select_region(none, KYIV_CITY, true, 201)));
  assert(!confirmed_clear(select_region(none, 14, true, 201)));
}


void source_replay_protection() {
  Builder b;
  Snapshot frame;
  assert(b.begin(1, NOW, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.commit(frame, 100));
  assert(b.begin(1, NOW - 1, NOW));
  assert(b.add(KYIV_CITY, YELLOW, WHOLE));
  assert(!b.commit(frame, 150));  // Older source must not win.
  assert(frame.levels[25] == RED && frame.received_ms == 100);
  assert(b.begin(1, NOW, NOW));
  assert(b.add(KYIV_CITY, YELLOW, WHOLE));
  assert(!b.commit(frame, 160));  // Same time, different data.
  assert(frame.levels[25] == RED);
  assert(b.begin(2, NOW, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(!b.commit(frame, 170));  // Same time, different row count.
  assert(b.begin(1, NOW, NOW));
  assert(b.add(KYIV_CITY, RED, WHOLE));
  assert(b.commit(frame, 180));  // Equal timestamp and bytes are cached.
  assert(frame.received_ms == 180 && frame.source_updated_s == NOW);
  assert(b.begin(1, NOW + 1, NOW + 1));
  assert(b.add(KYIV_CITY, YELLOW, PARTIAL));
  assert(b.commit(frame, 200));
  assert(frame.levels[25] == (RED | YELLOW));
}


void unobserved_region_is_not_calm() {
  Builder builder;
  Snapshot frame;
  assert(builder.begin(1, NOW, NOW));
  assert(builder.add(KYIV_CITY, RED, WHOLE));
  assert(builder.commit(frame, 100));
  const auto oblast = select_region(frame, 14, true, 101);
  assert(oblast.has_snapshot && oblast.alert_bits == 0);
  assert(!oblast.region_observed);
  assert(!oblast.full_coverage_verified);
  assert(!confirmed_clear(oblast));
  const auto city = select_region(frame, KYIV_CITY, true, 101);
  assert(city.alert_bits == RED && city.region_observed);
  assert(!confirmed_clear(city));
  // A newer but unverified empty list still cannot claim an all-clear.
  assert(builder.begin(0, NOW + 1, NOW + 1));
  assert(builder.commit(frame, 120));
  assert(frame.levels[25] == RED);
  assert(!confirmed_clear(select_region(frame, 14, true, 121)));
}

void observed_region_flags() {
  Builder builder;
  Snapshot frame;
  assert(builder.begin(2, NOW, NOW));
  assert(builder.add(KYIV_CITY, RED, WHOLE));
  assert(builder.add(14, YELLOW, PARTIAL));
  assert(builder.commit(frame, 100));
  const auto city = select_region(frame, KYIV_CITY, true, 101);
  const auto oblast = select_region(frame, 14, true, 101);
  assert(city.region_observed && oblast.region_observed);
  assert(frame.seen[25] == 1);
  assert(frame.seen[static_cast<std::size_t>(region_slot(14))] == 1);
  assert(!select_region(frame, 8, true, 101).region_observed);
  assert(builder.begin(0, NOW + 1, NOW + 1));
  assert(builder.commit(frame, 120));
  assert(frame.levels[25] == RED);
  assert(frame.levels[static_cast<std::size_t>(region_slot(14))] == YELLOW);
  assert(!select_region(frame, 14, true, 121).region_observed);
  assert(!select_region(frame, KYIV_CITY, true, 121).region_observed);
  assert(!frame.full_coverage_verified);
}

void newer_partial_never_clears_previous() {
  Builder builder;
  Snapshot accepted;
  assert(builder.begin(2, NOW, NOW));
  assert(builder.add(KYIV_CITY, RED, WHOLE));
  assert(builder.add(14, YELLOW, PARTIAL));
  assert(builder.commit(accepted, 100));
  assert(builder.begin(1, NOW + 1, NOW + 1));
  assert(builder.add(KYIV_CITY, YELLOW, PARTIAL));
  assert(builder.commit(accepted, 150));
  assert(accepted.levels[25] == (RED | YELLOW));
  assert(accepted.levels[static_cast<std::size_t>(region_slot(14))] == YELLOW);
  assert(!select_region(accepted, 14, true, 151).region_observed);
  assert(builder.begin(0, NOW + 2, NOW + 2));
  assert(builder.commit(accepted, 200));
  assert(accepted.levels[25] == (RED | YELLOW));
  assert(accepted.whole[25] == RED);
  assert(!confirmed_clear(select_region(accepted, 14, true, 201)));
  assert(builder.begin(0, NOW + 2, NOW + 2));
  assert(builder.commit(accepted, 210));
  assert(accepted.received_ms == 210);
}

void partial_replay_after_millis_wrap() {
  Builder builder;
  Snapshot frame;
  const uint32_t near_wrap = std::numeric_limits<uint32_t>::max() - 90U;
  assert(builder.begin(1, NOW, NOW));
  assert(builder.add(KYIV_CITY, RED, WHOLE));
  assert(builder.commit(frame, near_wrap));
  assert(builder.begin(1, NOW + 1, NOW + 1));
  assert(builder.add(14, YELLOW, PARTIAL));
  assert(builder.commit(frame, near_wrap + 10U));
  assert(frame.levels[25] == RED);
  assert(frame.levels[static_cast<std::size_t>(region_slot(14))] == YELLOW);
  assert(builder.begin(1, NOW + 1, NOW + 1));
  assert(builder.add(14, YELLOW, PARTIAL));
  assert(builder.commit(frame, 25));  // Identical cache across millis wrap.
  assert(fresh(frame, 50));
  assert(!select_region(frame, KYIV_CITY, true, 50).region_observed);
  assert(builder.begin(1, NOW + 1, NOW + 1));
  assert(builder.add(14, RED, WHOLE));
  assert(!builder.commit(frame, 30));  // Contradiction at equal source time.
  assert(frame.received_ms == 25);
  assert(builder.begin(0, NOW, NOW + 1));
  assert(!builder.commit(frame, 40));  // Older source cannot roll back.
  assert(builder.begin(0, NOW + 2, NOW + 2));
  assert(builder.commit(frame, 60));
  assert(frame.levels[25] == RED);
  assert(frame.levels[static_cast<std::size_t>(region_slot(14))] == YELLOW);
  assert(!confirmed_clear(select_region(frame, KYIV_CITY, true, 61)));
  assert(!fresh(frame, 60 + FRESH_MS));
}

int main() {
  city_oblast_independent();
  partial_mixed();
  atomic_malformed_batch();
  strict_levels_and_scopes();
  count_limits();
  empty_snapshot_only_if_valid();
  update_time_limits();
  wrap_and_stale();
  recovered_after_bad_response();
  reordering_is_stable();
  diagnostic_quality_never_erases_alert();
  region_card_never_merges_kyiv();
  calm_requires_fresh_verified_snapshot();
  source_replay_protection();
  unobserved_region_is_not_calm();
  observed_region_flags();
  newer_partial_never_clears_previous();
  partial_replay_after_millis_wrap();
  std::puts("TRYVOHA_BOUNDED_CONTRACT=PASS cases=18 offline no_runtime");
}
