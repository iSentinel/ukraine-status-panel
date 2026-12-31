// Host checks for the .483 features. Prints one line per failed check.
#include <cmath>
#include <cstdio>
#include <string>

#include "components/usp_svitlobot/power_gate.h"
#include "esphome/components/usp_ai_direct/ai_parse.h"
#include "include/usp_ai_direct_view.h"
#include "include/usp_mains_state.h"
#include "include/usp_map_legend.h"
#include "include/usp_power_fact.h"
#include "include/usp_power_silence.h"
#include "include/usp_power_phases.h"

static int checks = 0, failed = 0;
#define CHECK(condition) \
  do { \
    ++checks; \
    if (!(condition)) { ++failed; std::printf("FAILED line %d: %s\n", __LINE__, #condition); } \
  } while (0)

using usp_mains_state::State;
using usp_mains_state::classify;
using namespace esphome::usp_ai_direct;

struct Phase {
  bool valid;
  float voltage, current, act_power, freq;
};

static void mains() {
  CHECK(classify(true, true, false, 230) == State::ON);
  CHECK(classify(true, true, false, 100) == State::ON);
  CHECK(classify(true, true, false, 0) == State::OFF);
  CHECK(classify(true, true, false, 75) == State::UNKNOWN);
  CHECK(classify(true, true, false, -1) == State::UNKNOWN);
  CHECK(classify(true, true, false, NAN) == State::UNKNOWN);
  // A silent, faulty or stale meter never means "no power".
  CHECK(classify(false, true, false, 0) == State::UNKNOWN);
  CHECK(classify(true, false, false, 0) == State::UNKNOWN);
  CHECK(classify(true, true, true, 230) == State::UNKNOWN);
}

static void fact() {
  usp_power_fact::Recorder day;
  const uint32_t today = usp_power_fact::day_number(2026, 12, 24);
  CHECK(today == 20811);  // date -d 2026-12-24 +%s / 86400
  day.roll(today);
  CHECK(day.totals(600).unknown == 600);
  CHECK(usp_power_fact::summary(day.totals(600), 0) == "Факт: немає даних Shelly");
  CHECK(day.record(today, 0, State::ON));
  CHECK(!day.record(today, 4, State::ON));      // Same step, nothing new.
  CHECK(day.record(today, 4, State::OFF));      // A short outage wins.
  CHECK(!day.record(today, 4, State::ON));
  CHECK(day.at(0) == State::OFF);
  CHECK(day.record(today, 7, State::ON));
  CHECK(!day.record(today, 12, State::UNKNOWN));
  CHECK(day.record(today, 1439, State::ON));
  CHECK(!day.record(today, 1440, State::ON) && !day.record(today, -1, State::ON));
  CHECK(day.at(287) == State::ON && day.at(288) == State::UNKNOWN);
  const auto sum = day.totals(20);
  CHECK(sum.off == 5 && sum.on == 5 && sum.unknown == 10);
  CHECK(usp_power_fact::summary(sum, 1) == "Факт: есть 0:05 · нет 0:05 · без данных 0:10");
  // Restart: the saved day comes back; a foreign record does not.
  usp_power_fact::Recorder after;
  CHECK(after.restore(*day.find(today)) && after.today() == today && after.at(0) == State::OFF);
  usp_power_fact::Day foreign = *day.find(today);
  foreign.magic = 1;
  CHECK(!after.restore(foreign) && after.at(1) == State::ON);
  // Midnight starts an empty day and keeps yesterday.
  CHECK(after.roll(today + 1) && !after.roll(today + 1));
  CHECK(after.totals(1440).unknown == 1440 && after.at(today, 0) == State::OFF);
  // The single day of the first .483 builds is taken over once.
  usp_power_fact::OldDay old{usp_power_fact::OLD_MAGIC, 20261224, day.find(today)->fact};
  usp_power_fact::Recorder taken;
  CHECK(taken.restore_old(old) && taken.at(today, 0) == State::OFF && taken.today() == today);
  CHECK(!taken.restore_old({}));
}

/** A day of the outage schedule as the panel gives it. */
struct Timeline {
  struct Slot { uint16_t start_min, end_min; uint8_t type; };
  bool confirmed{true};
  size_t count{0};
  Slot slots[4]{};
};

/** Seven days, the schedule beside them, and what they add up to. */
static void week() {
  using namespace usp_power_fact;
  CHECK(date_text(day_number(2026, 12, 24)) == "24.12" && date_text(day_number(2028, 2, 29)) == "29.02");
  CHECK(date_text(day_number(2027, 1, 1)) == "01.01" && date_text(day_number(2027, 3, 1)) == "01.03");
  CHECK(day_number(2028, 3, 1) - day_number(2028, 2, 28) == 2);
  const uint32_t today = day_number(2027, 1, 2);
  Recorder log;
  log.roll(today - 1);
  Timeline plan{true, 2, {{60, 120, 2}, {120, 180, 3}}};
  CHECK(log.record_plan(0, plan, false) && !log.record_plan(0, plan, false));
  CHECK(log.plan_at(today - 1, 11) == Plan::ON && log.plan_at(today - 1, 12) == Plan::OFF);
  CHECK(log.plan_at(today - 1, 24) == Plan::POSSIBLE && log.plan_at(today - 1, 36) == Plan::ON);
  // The cut came 30 minutes late and lasted into the "possible" hours.
  for (int m = 0; m < 240; m += 5) log.record(today - 1, m, m >= 90 && m < 150 ? State::OFF : State::ON);
  auto sum = log.totals(today - 1, 240);
  CHECK(sum.off == 60 && sum.on == 180 && sum.compared == 180 && sum.matched == 150 && sum.unplanned == 0);
  CHECK(day_line(sum, 1) == "нет 1:00 · совпало 83 %");
  // A changed schedule leaves the past alone; an emergency empties the rest.
  Timeline later{true, 1, {{0, 1440, 2}}};
  CHECK(log.record_plan(300, later, false));
  CHECK(log.plan_at(today - 1, 0) == Plan::ON && log.plan_at(today - 1, 60) == Plan::OFF);
  CHECK(log.record_plan(600, Timeline{false}, true) && log.plan_at(today - 1, 119) == Plan::OFF);
  CHECK(log.plan_at(today - 1, 120) == Plan::UNKNOWN);
  CHECK(!log.record_plan(600, Timeline{false}, false));  // Provider silent.
  // A cut over midnight is written into both days; unplanned at night.
  CHECK(log.known_until() == (static_cast<int64_t>(today - 1) * 1440 + 240) * 60);
  log.roll(today);
  CHECK(log.known_until() == (static_cast<int64_t>(today - 1) * 1440 + 240) * 60);
  log.record_plan(0, Timeline{}, false);
  CHECK(log.record_cut((static_cast<int64_t>(today) * 1440 - 60) * 60, (static_cast<int64_t>(today) * 1440 + 29) * 60));
  CHECK(log.at(today - 1, 275) == State::UNKNOWN && log.at(today - 1, 276) == State::OFF);
  CHECK(log.at(0) == State::OFF && log.at(5) == State::OFF && log.at(6) == State::UNKNOWN);
  sum = log.week(60);
  CHECK(sum.off == 60 + 60 + 30 && sum.unplanned == 30 && sum.unknown == 1440 - 300 + 30);
  CHECK(week_line(sum, 1) == "Всего: без света 2:30 · вне графика 0:30 · без графика 1:00 · без данных 19:30 · совпало 71 %");
  CHECK(day_line({}, 1) == "нет данных" && day_line({0, 5, 0, 0, 0, 0}, 2) == "off 0:05 · no schedule");
  // An outage or a new plan is written at once, "still on" every 15 minutes.
  Recorder quiet;
  quiet.roll(today);
  CHECK(quiet.record(today, 0, State::ON) && quiet.save_due(0));
  while (quiet.next_unsaved() != nullptr) {}
  CHECK(quiet.record(today, 5, State::ON) && !quiet.save_due(5) && quiet.save_due(15));
  while (quiet.next_unsaved() != nullptr) {}
  CHECK(!quiet.save_due(30));
  CHECK(quiet.record(today, 20, State::OFF) && quiet.save_due(20));
  while (quiet.next_unsaved() != nullptr) {}
  CHECK(quiet.record_plan(21, Timeline{}, false) && quiet.save_due(21));
  // Only changed days are written; older than a week is refused.
  int saved = 0;
  while (log.next_unsaved() != nullptr) ++saved;
  CHECK(saved == 2 && log.next_unsaved() == nullptr);
  CHECK(!log.record(today - 7, 0, State::ON) && !log.record(today + 1, 0, State::ON));
  CHECK(log.record(today - 6, 0, State::ON) && log.next_unsaved()->number == today - 6);
  log.roll(today + 6);
  CHECK(log.find(today - 1) == nullptr && log.find(today) != nullptr);
  CHECK(log.record_cut(0, (static_cast<int64_t>(today + 6) * 1440) * 60) && log.week(0).off == 6 * 1440);
}

/** The meter goes off with the mains and tells later when it was back. */
static void power_cut() {
  usp_power_fact::CutFinder finder;
  CHECK(finder.observe(State::ON, 1000, 0, 500).to == 0);  // Start unknown.
  CHECK(finder.observe(State::ON, 1010, 0, 500).to == 0);
  CHECK(finder.observe(State::UNKNOWN, 1020, 0, 0).to == 0);
  auto cut = finder.observe(State::ON, 5000, 0, 4900);
  CHECK(cut.from == 1010 && cut.to == 4900);
  CHECK(finder.observe(State::ON, 5010, 0, 4900).to == 0);  // Told once.
  finder.observe(State::UNKNOWN, 5020, 0, 0);
  CHECK(finder.observe(State::ON, 9000, 0, 0).to == 0);  // Only Wi-Fi was lost.
  // The panel lost power too: the saved day tells when it was last known.
  usp_power_fact::CutFinder restarted;
  CHECK(restarted.observe(State::UNKNOWN, 5000, 3000, 0).to == 0);
  cut = restarted.observe(State::ON, 5010, 3000, 4900);
  CHECK(cut.from == 3000 && cut.to == 4900);
  // The panel restarted alone, inside the five minutes already saved.
  usp_power_fact::CutFinder alone;
  CHECK(alone.observe(State::ON, 5100, 5200, 4900).to == 0);

  usp_power_fact::Recorder day;
  const uint32_t today = usp_power_fact::day_number(2026, 12, 24);
  const int64_t midnight = static_cast<int64_t>(today) * 86400;
  day.roll(today);
  CHECK(day.known_until() == 0);
  day.record(today, 61, State::ON);
  CHECK(day.known_until() == midnight + 65 * 60);
  CHECK(day.record_cut(midnight + 64 * 60, midnight + 121 * 60));
  CHECK(!day.record_cut(midnight + 64 * 60, midnight + 121 * 60));
  CHECK(day.at(11) == State::UNKNOWN && day.at(12) == State::OFF);
  CHECK(day.at(24) == State::OFF && day.at(25) == State::UNKNOWN);
  CHECK(day.known_until() == midnight + 125 * 60);
}

/** A silent meter is "probably no power" until the meter itself answers. */
static void silence() {
  using namespace usp_power_fact;
  usp_power_silence::Watch watch;
  watch.observe(true, 1000, 0);
  CHECK(!watch.likely_off());  // Never seen: nothing to conclude from.
  watch.observe(true, 1000, 990);
  CHECK(!watch.likely_off());  // A short gap is ordinary Wi-Fi trouble.
  watch.observe(true, 1170, 990);
  CHECK(watch.likely_off() && watch.since() == 990);
  watch.observe(false, 1180, 990);  // The home network itself is down.
  CHECK(!watch.likely_off());
  watch.observe(true, 990 + 2 * 86400, 990);  // Too long for a power cut.
  CHECK(!watch.likely_off());

  Recorder log;
  const uint32_t today = day_number(2026, 12, 31);
  const int64_t midnight = static_cast<int64_t>(today) * 86400;
  log.roll(today);
  log.record_plan(0, Timeline{true, 1, {{120, 180, 2}}}, false);
  log.record(today, 0, State::ON);
  CHECK(log.record_likely(midnight, midnight + 29 * 60));
  CHECK(log.at(0) == State::ON && log.at(5) == State::LIKELY_OFF);  // A reading wins.
  CHECK(log.known_until() == midnight + 5 * 60);  // A guess is not a reading.
  auto sum = log.totals(30);
  CHECK(sum.on == 5 && sum.likely == 25 && sum.off == 25 && sum.unplanned == 0);
  // The meter answers: the real cut is marked, the rest of the guess goes.
  CHECK(log.record_cut(midnight + 10 * 60, midnight + 14 * 60));
  CHECK(log.clear_likely() && !log.clear_likely());
  CHECK(log.at(2) == State::OFF && log.at(1) == State::UNKNOWN && log.at(5) == State::UNKNOWN);
  sum = log.totals(30);
  CHECK(sum.likely == 0 && sum.off == 5 && sum.unknown == 20);

  using usp_power_silence::plan_line;
  CHECK(plan_line(log, 60, 1) == "Вне графика: свет должен быть");
  CHECK(plan_line(log, 125, 1) == "По графику: нет до 03:00");
  CHECK(plan_line(Recorder{}, 60, 2) == "No schedule for this time");
  CHECK(usp_power_silence::since_line(midnight + 190 * 60, midnight + 383 * 60, 1) ==
        "Shelly молчит с 03:10 · 3:13");
  CHECK(usp_power_silence::since_line(midnight - 60, midnight + 60, 2) ==
        "Shelly silent since 30.12 23:59 · 0:02");
  // The meter did not say when it started: ask again before deciding.
  CutFinder finder;
  finder.observe(State::ON, 1000, 0, 0);
  CHECK(finder.observe(State::ON, 5000, 0, 0, false).to == 0 && finder.last_on() == 1000);
  const auto cut = finder.observe(State::ON, 5010, 0, 4900);
  CHECK(cut.from == 1000 && cut.to == 4900);
}

static void phases() {
  CHECK(usp_power_phases::row(0, Phase{true, 231.4f, 1.25f, 250, 50}, "") ==
        "L1 · 231 V · 1.25 A · 250 W · 50.0 Hz");
  CHECK(usp_power_phases::row(2, Phase{false, 231, 1, 2, 50}, "?") ==
        "L3? · -- V · -- A · -- W · -- Hz");
  CHECK(usp_power_phases::row(1, Phase{true, 0, NAN, 0, 0}, "!") ==
        "L2! · 0 V · -- A · 0 W · 0.0 Hz");
}

static void legend() {
  const int states[5] = {0, 1, 4, 2, 64};
  CHECK(usp_map_legend::alerts(states, 5) == 3);
  const int calm[3] = {1, 1, 0};
  CHECK(usp_map_legend::known(1, calm, 3));
  CHECK(!usp_map_legend::known(2, calm, 3));  // old "no alerts" is not shown
  CHECK(usp_map_legend::known(2, states, 5));  // an old alert still warns
  CHECK(!usp_map_legend::known(0, states, 5));
  CHECK(usp_map_legend::title("Мапа", true, 3) == "Мапа: 3");
  CHECK(usp_map_legend::title("Мапа", true, 0) == "Мапа: 0");
  CHECK(usp_map_legend::title("Мапа", false, 0) == "Мапа");
  CHECK(usp_map_legend::title("Мапа", true, 2, true) == "Мапа: 2+");
  // Every state colour of the map must be explained by some legend row.
  for (const int state : {0, 1, 2, 4, 8, 16, 32, 64, 128}) {
    bool found = false;
    for (const auto &entry : usp_map_legend::ENTRIES)
      found |= usp_alert_region_colors::color_hex(entry.state, 0) ==
               usp_alert_region_colors::color_hex(state, 0);
    CHECK(found);
  }
}

static void svitlobot() {
  esphome::usp_svitlobot::PowerGate gate;
  CHECK(!gate.open(0));
  gate.observe(true, 1000);
  CHECK(!gate.open(1000));                       // One reading is not enough.
  for (uint64_t now = 11000; now <= 31000; now += 10000) gate.observe(true, now);
  CHECK(gate.open(31000) && gate.open(66000));
  CHECK(!gate.open(66001));                      // Shelly went silent.
  gate.observe(true, 100000);                    // After a gap start again.
  CHECK(!gate.open(100000));
  gate.observe(true, 120000);
  CHECK(gate.open(120000));
  gate.observe(false, 121000);                   // Outage or unknown: silence.
  CHECK(!gate.open(121000));
  gate.observe(true, 131000);
  CHECK(!gate.open(131000));
}

static void ai_answers() {
  Snapshot out;
  CHECK(parse_answer(Provider::OPENROUTER,
      R"({"data":{"label":"x","limit":50,"limit_remaining":12.5,"limit_reset":"monthly","usage":80,"usage_monthly":37.5}})", &out));
  CHECK(out.has_limit && out.limit == 50 && out.remaining == 12.5f && out.spent == 37.5f);
  CHECK(std::string(out.period) == "monthly" && std::string(out.currency) == "USD");
  CHECK(parse_answer(Provider::OPENROUTER,
      R"({"data":{"limit":null,"limit_remaining":null,"limit_reset":null,"usage_monthly":0}})", &out));
  CHECK(!out.has_limit && out.period[0] == '\0');
  for (const char *bad : {"", "[]", "{}", "not json", R"({"data":{}})",
                          R"({"data":{"limit":5,"usage_monthly":1}})",
                          R"({"data":{"limit":-5,"limit_remaining":1,"usage_monthly":1}})"})
    CHECK(!parse_answer(Provider::OPENROUTER, bad, &out));
  CHECK(!out.has_limit);                         // A bad answer changes nothing.
  CHECK(parse_answer(Provider::DEEPSEEK,
      R"({"is_available":true,"balance_infos":[{"currency":"CNY","total_balance":"110.00"},{"currency":"USD","total_balance":"7.25"}]})", &out));
  CHECK(out.available && out.remaining == 7.25f && std::string(out.currency) == "USD");
  CHECK(parse_answer(Provider::DEEPSEEK,
      R"({"is_available":false,"balance_infos":[{"currency":"CNY","total_balance":0}]})", &out));
  CHECK(!out.available && std::string(out.currency) == "CNY");
  for (const char *bad : {R"({"is_available":true})", R"({"is_available":true,"balance_infos":[]})",
                          R"({"balance_infos":[{"currency":"USD","total_balance":"1"}]})",
                          R"({"is_available":true,"balance_infos":[{"currency":"USD","total_balance":"1x"}]})"})
    CHECK(!parse_answer(Provider::DEEPSEEK, bad, &out));
  CHECK(usable_key("sk-or-v1-0123456789abcdef"));
  CHECK(!usable_key("short") && !usable_key("bad key 12345") && !usable_key("line\r\nbreak1234"));
  CHECK(!usable_key(std::string(129, 'a')) && usable_key(std::string(128, 'a')));
}

static void ai_cards() {
  using usp_ai_direct_view::card;
  Snapshot data;
  CHECK(card(Provider::DEEPSEEK, data, 0, 0).value == "Не налаштовано");
  data.status = Status::BAD_KEY;
  CHECK(card(Provider::DEEPSEEK, data, 0, 1).status == "Ключ не принят");
  data = Snapshot{};
  parse_answer(Provider::OPENROUTER,
      R"({"data":{"limit":50,"limit_remaining":5,"limit_reset":"weekly","usage_monthly":45}})", &data);
  data.status = Status::READY;
  data.has_data = true;
  auto view = card(Provider::OPENROUTER, data, 5 * 60000, 0);
  CHECK(view.value == "Залишок: 5.00 із 50.00 USD" && view.bar == 10 && view.color == 0xF87171);
  CHECK(view.status == "Оновлено 5 хв тому" && view.note == "Ліміт на тиждень");
  data.status = Status::FAILED;                  // Old numbers are marked.
  CHECK(card(Provider::OPENROUTER, data, 0, 2).status == "No connection · Updated 0 min ago");
  data.has_limit = false;
  view = card(Provider::OPENROUTER, data, 0, 0);
  CHECK(view.bar == -1 && view.value == "Ліміт ключа не задано");
}

int main() {
  mains();
  fact();
  week();
  power_cut();
  silence();
  phases();
  legend();
  svitlobot();
  ai_answers();
  ai_cards();
  std::printf("checks=%d failed=%d\n", checks, failed);
  return failed != 0;
}
