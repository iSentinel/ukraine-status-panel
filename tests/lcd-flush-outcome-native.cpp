#include "lcd_flush_outcome_model.h"

#include <cassert>
#include <cstdint>
#include <iostream>

using usp_lcd_future::FlushOutcome;
using usp_lcd_future::Outcome;

void test_nonlast_and_paused() {
  FlushOutcome state;
  assert(state.flush(false, false) == Outcome::IMMEDIATE_READY);
  assert(state.flush(true, true) == Outcome::IMMEDIATE_READY);
  const auto count = state.totals();
  assert(count.flushes == 2 && count.lvgl_ready == 2);
  assert(count.nonlast_or_paused == 2);
  assert(count.hardware_confirmed == 0 && !state.pending());
}

void test_submit_failure_not_hardware_success() {
  FlushOutcome state;
  assert(state.flush(true, false, false) == Outcome::IMMEDIATE_READY);
  const auto count = state.totals();
  assert(count.submit_failed == 1 && count.lvgl_ready == 1);
  assert(count.hardware_confirmed == 0 && !state.pending());
}

void test_exactly_once_success() {
  FlushOutcome state;
  assert(state.flush(true, false) == Outcome::PENDING_FRAME);
  assert(state.pending());
  assert(state.wait(true, false, false) == Outcome::FRAME_CONFIRMED);
  assert(!state.pending());
  assert(state.totals().hardware_confirmed == 1);
  assert(state.totals().lvgl_ready == 1);
}

void test_late_recovery() {
  FlushOutcome state;
  assert(state.flush(true, false) == Outcome::PENDING_FRAME);
  assert(state.wait(false, true, false) == Outcome::LATE_FRAME_CONFIRMED);
  const auto count = state.totals();
  assert(count.hardware_confirmed == 1 && count.late_confirmed == 1);
  assert(count.lvgl_ready == 1 && count.hard_restarts == 0);
}

void test_restart_success_not_frame_confirmation() {
  FlushOutcome state;
  assert(state.flush(true, false) == Outcome::PENDING_FRAME);
  assert(state.wait(false, false, true) == Outcome::UNCONFIRMED_TIMEOUT);
  const auto count = state.totals();
  assert(count.lvgl_ready == 1 && count.hardware_confirmed == 0);
  assert(count.hard_restarts == 1);
  assert(count.unconfirmed_after_restart == 0);
}

void test_failed_restart_unconfirmed() {
  FlushOutcome state;
  assert(state.flush(true, false) == Outcome::PENDING_FRAME);
  assert(state.wait(false, false, false) == Outcome::UNCONFIRMED_TIMEOUT);
  const auto count = state.totals();
  assert(count.lvgl_ready == 1 && count.hardware_confirmed == 0);
  assert(count.unconfirmed_after_restart == 1);
}

void test_duplicate_and_out_of_order() {
  FlushOutcome state;
  assert(state.wait(true, false, false) == Outcome::INVALID_TRANSITION);
  assert(state.flush(true, false) == Outcome::PENDING_FRAME);
  assert(state.flush(true, false) == Outcome::INVALID_TRANSITION);
  assert(state.wait(true, false, false) == Outcome::FRAME_CONFIRMED);
  assert(state.wait(true, false, false) == Outcome::INVALID_TRANSITION);
  assert(state.totals().invalid_transitions == 3);
  assert(state.totals().lvgl_ready == 1);
}

void test_many_flushes_separate_confirmation() {
  FlushOutcome state;
  for (uint32_t i = 0; i < 10000; ++i) {
    assert(state.flush(true, false) == Outcome::PENDING_FRAME);
    const bool confirmed = i % 3 == 0;
    const auto outcome = state.wait(confirmed, false, false);
    assert(outcome == (confirmed ? Outcome::FRAME_CONFIRMED
                                 : Outcome::UNCONFIRMED_TIMEOUT));
  }
  const auto count = state.totals();
  assert(count.lvgl_ready == 10000 && count.flushes == 10000);
  assert(count.hardware_confirmed == 3334);
  assert(count.hard_restarts == 6666);
  assert(count.unconfirmed_after_restart == 6666);
}

int main() {
  test_nonlast_and_paused();
  test_submit_failure_not_hardware_success();
  test_exactly_once_success();
  test_late_recovery();
  test_restart_success_not_frame_confirmation();
  test_failed_restart_unconfirmed();
  test_duplicate_and_out_of_order();
  test_many_flushes_separate_confirmation();
  std::cout << "LCD_FLUSH_OUTCOME=PASS cases=8 simulated_no_hardware\n";
}
