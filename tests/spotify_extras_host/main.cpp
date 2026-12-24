// Checks the sleep timer and the air-raid alert rules for Spotify
// (include/usp_spotify_extras.h) on a computer, without a panel.
#include "usp_spotify_extras.h"
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>

using namespace usp_spotify_extras;

namespace {

constexpr uint32_t MINUTE = MS_PER_MINUTE;

/// Facts for a connected player; tests change only what they need.
Facts playing_facts(bool alert, AlertAction action, uint8_t volume = 60) {
  Facts facts{};
  facts.known = true;
  facts.alert = alert;
  facts.playing = true;
  facts.volume = volume;
  facts.action = action;
  return facts;
}

void choices_cycle() {
  assert(next_sleep_minutes(0) == 15);
  assert(next_sleep_minutes(15) == 30);
  assert(next_sleep_minutes(30) == 60);
  assert(next_sleep_minutes(60) == 90);
  assert(next_sleep_minutes(90) == 0);
  assert(next_sleep_minutes(7) == 0);  // unknown value restarts the list
  assert(alert_action_from(9) == AlertAction::NOTHING);
  assert(next_alert_action(AlertAction::NOTHING) == AlertAction::PAUSE);
  assert(next_alert_action(AlertAction::PAUSE) == AlertAction::QUIETER);
  assert(next_alert_action(AlertAction::QUIETER) == AlertAction::NOTHING);
}

void home_alert_rule() {
  assert(home_alert(1, true, true, 2));
  assert(!home_alert(1, true, true, 1));   // no alert
  assert(!home_alert(1, true, true, 0));   // unknown
  assert(!home_alert(2, true, true, 2));   // stale data
  assert(!home_alert(1, false, true, 2));  // not valid
  assert(!home_alert(1, true, false, 2));  // region not supported
}

/// Also checks the time counter wrapping past its largest value.
void sleep_timer_counts_down(uint32_t start) {
  SleepTimer timer;
  assert(timer.minutes_left(start) == 0 && !timer.take_due(start));
  assert(timer.cycle(start) == 15);
  assert(timer.minutes_left(start) == 15);
  assert(timer.minutes_left(start + 14 * MINUTE + 1) == 1);
  assert(!timer.take_due(start + 15 * MINUTE - 1));
  assert(timer.take_due(start + 15 * MINUTE));
  assert(!timer.take_due(start + 15 * MINUTE + 1));  // only once
  assert(timer.minutes_left(start + 15 * MINUTE) == 0);
  assert(timer.cycle(start) == 15);  // after it ended, starts from the first
  assert(timer.cycle(start) == 30);  // while running, moves to the next
  assert(timer.cycle(start) == 60 && timer.cycle(start) == 90);
  assert(timer.cycle(start) == 0 && timer.minutes_left(start) == 0);
}

void sleep_timer_pauses_only_when_playing() {
  Rules rules;
  rules.sleep().set(15, 0);
  Facts facts = playing_facts(false, AlertAction::NOTHING);
  assert(!rules.tick(facts, 15 * MINUTE - 1).any());
  assert(rules.tick(facts, 15 * MINUTE).pause);
  rules.sent(true);
  assert(!rules.tick(facts, 15 * MINUTE + 1000).any());
  rules.sleep().set(15, 0);
  facts.playing = false;
  assert(!rules.tick(facts, 15 * MINUTE).any());
}

void alert_pause() {
  Rules rules;
  assert(!rules.tick(playing_facts(false, AlertAction::PAUSE), 0).any());
  const Step step = rules.tick(playing_facts(true, AlertAction::PAUSE), 1000);
  assert(step.pause && !step.set_volume);
  rules.sent(true);
  assert(!rules.tick(playing_facts(true, AlertAction::PAUSE), 2000).any());
  // The alert ends: nothing is resumed automatically.
  assert(!rules.tick(playing_facts(false, AlertAction::PAUSE), 3000).any());
}

void alert_quieter_and_back() {
  Rules rules;
  rules.tick(playing_facts(false, AlertAction::QUIETER, 60), 0);
  Step step = rules.tick(playing_facts(true, AlertAction::QUIETER, 60), 1000);
  assert(step.set_volume && step.volume == QUIET_VOLUME && !step.pause);
  rules.sent(true);
  step = rules.tick(playing_facts(false, AlertAction::QUIETER, QUIET_VOLUME), 2000);
  assert(step.set_volume && step.volume == 60);
  rules.sent(true);
  assert(!rules.tick(playing_facts(false, AlertAction::QUIETER, 60), 3000).any());
}

void alert_quieter_skips() {
  Rules rules;
  // Already quiet, or the volume is not known: nothing to do or to restore.
  assert(!rules.tick(playing_facts(true, AlertAction::QUIETER, 10), 0).any());
  assert(!rules.tick(playing_facts(false, AlertAction::QUIETER, 10), 1000).any());
  assert(!rules.tick(playing_facts(true, AlertAction::QUIETER, NO_VOLUME), 2000).any());
  assert(!rules.tick(playing_facts(false, AlertAction::QUIETER, NO_VOLUME), 3000).any());
  // "Nothing" does nothing.
  assert(!rules.tick(playing_facts(true, AlertAction::NOTHING), 4000).any());
}

void refused_commands_retry_then_stop() {
  Rules rules;
  rules.tick(playing_facts(false, AlertAction::PAUSE), 0);
  for (unsigned attempt = 0; attempt < MAX_ATTEMPTS; ++attempt) {
    assert(rules.tick(playing_facts(true, AlertAction::PAUSE), 1000 * attempt).pause);
    rules.sent(false);
  }
  assert(!rules.tick(playing_facts(true, AlertAction::PAUSE), 20000).any());
}

void unknown_or_paused_player() {
  Rules rules;
  Facts unknown{};
  unknown.alert = true;
  unknown.action = AlertAction::PAUSE;
  assert(!rules.tick(unknown, 0).any());  // facts not known: wait
  assert(rules.tick(playing_facts(true, AlertAction::PAUSE), 1000).pause);
  Facts paused = playing_facts(true, AlertAction::PAUSE);
  paused.playing = false;  // someone paused it already
  assert(!rules.tick(paused, 2000).any());
}

void button_texts() {
  char text[64]{};
  sleep_text(text, sizeof(text), 2, 0);
  assert(std::strcmp(text, "Sleep timer: off") == 0);
  sleep_text(text, sizeof(text), 0, 25);
  assert(std::strcmp(text, "Таймер сну: 25 хв") == 0);
  sleep_text(text, sizeof(text), 1, 90);
  assert(std::strcmp(text, "Таймер сна: 90 мин") == 0);
  alert_text(text, sizeof(text), 2, AlertAction::QUIETER);
  assert(std::strcmp(text, "During alert: quieter") == 0);
  alert_text(text, sizeof(text), 0, AlertAction::PAUSE);
  assert(std::strcmp(text, "Під час тривоги: пауза") == 0);
  alert_text(text, sizeof(text), 1, AlertAction::NOTHING);
  assert(std::strcmp(text, "При тревоге: ничего") == 0);
}

}  // namespace

int main() {
  choices_cycle();
  home_alert_rule();
  sleep_timer_counts_down(1000);
  sleep_timer_counts_down(UINT32_MAX - 5 * MINUTE);
  sleep_timer_pauses_only_when_playing();
  alert_pause();
  alert_quieter_and_back();
  alert_quieter_skips();
  refused_commands_retry_then_stop();
  unknown_or_paused_player();
  button_texts();
  std::puts("SPOTIFY_EXTRAS_NATIVE=PASS cases=11");
  return 0;
}
