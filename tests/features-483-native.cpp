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
  const uint32_t today = usp_power_fact::date_key(2026, 12, 24);
  CHECK(today == 20261224);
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
  CHECK(after.restore(day.day()) && after.at(0) == State::OFF);
  usp_power_fact::Day foreign;
  foreign.magic = 1;
  CHECK(!after.restore(foreign) && after.at(1) == State::ON);
  // Midnight clears everything, also when the first reading is unknown.
  CHECK(after.record(today + 1, 0, State::UNKNOWN));
  CHECK(after.totals(1440).unknown == 1440);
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
  const uint32_t today = usp_power_fact::date_key(2026, 12, 24);
  CHECK(day.known_until() == 0);
  day.record(today, 61, State::ON);
  CHECK(day.known_until() == 65);
  CHECK(day.record_cut(today, 64, 121) && !day.record_cut(today, 64, 121));
  CHECK(day.at(11) == State::UNKNOWN && day.at(12) == State::OFF);
  CHECK(day.at(24) == State::OFF && day.at(25) == State::UNKNOWN);
  CHECK(day.known_until() == 125);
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
  power_cut();
  phases();
  legend();
  svitlobot();
  ai_answers();
  ai_cards();
  std::printf("checks=%d failed=%d\n", checks, failed);
  return failed != 0;
}
