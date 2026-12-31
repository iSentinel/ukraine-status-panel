#pragma once
// What to say while the Shelly meter is silent. It is fed from the mains, so
// a silence on a working home network most likely means that there is no
// power. The outage schedule tells whether that was to be expected.

#include <cstdint>
#include <cstdio>
#include <string>

#include "usp_power_fact.h"

namespace usp_power_silence {

constexpr uint32_t WAIT_SECONDS = 180;  // Shorter gaps are ordinary Wi-Fi trouble.
// After two days a broken meter or a lost address is more likely.
constexpr uint32_t GIVE_UP_SECONDS = 2 * 86400;

/** Decides whether the meter's silence looks like a power cut. */
class Watch {
 public:
  /**
   * silent    - the home network works, but the meter does not answer.
   * now       - seconds of the panel's clock.
   * last_seen - time of the last reading with power, 0 = none.
   */
  void observe(bool silent, uint32_t now, uint32_t last_seen) {
    this->since_ = last_seen;
    this->likely_ = silent && last_seen != 0 && now >= last_seen + WAIT_SECONDS &&
                    now - last_seen < GIVE_UP_SECONDS;
  }

  bool likely_off() const { return this->likely_; }
  /** When the power was seen last. */
  uint32_t since() const { return this->since_; }

 private:
  uint32_t since_{0};
  bool likely_{false};
};

inline Watch &watch() {
  static Watch instance;
  return instance;
}

inline const char *title(unsigned language) {
  static constexpr const char *const TEXT[] = {
      "Схоже, світла немає", "Похоже, света нет", "Power likely off"};
  return TEXT[language < 3 ? language : 0];
}

/** "Shelly молчит с 03:10 · 3:13"; the date is added for an earlier day. */
inline std::string since_line(int64_t from, int64_t now, unsigned language) {
  static constexpr const char *const FORMAT[] = {
      "Shelly мовчить з %s%02d:%02d · %d:%02d", "Shelly молчит с %s%02d:%02d · %d:%02d",
      "Shelly silent since %s%02d:%02d · %d:%02d"};
  const std::string date = from / 86400 == now / 86400
      ? "" : usp_power_fact::date_text(static_cast<uint32_t>(from / 86400)) + " ";
  const int start = static_cast<int>(from % 86400 / 60);
  const int lasted = static_cast<int>((now - from) / 60);
  char text[80];
  std::snprintf(text, sizeof(text), FORMAT[language < 3 ? language : 0], date.c_str(),
                start / 60, start % 60, lasted / 60, lasted % 60);
  return text;
}

/** Is this outage in the schedule? For an expected one also its end. */
inline std::string plan_line(const usp_power_fact::Recorder &log, int minute, unsigned language) {
  using usp_power_fact::Plan;
  static constexpr const char *const TEXT[][3] = {
      {"Графіка на цей час немає", "Графика на это время нет", "No schedule for this time"},
      {"Поза графіком: світло має бути", "Вне графика: свет должен быть",
       "Unplanned: power was promised"},
      {"За графіком: немає до %02d:%02d", "По графику: нет до %02d:%02d",
       "On schedule: off until %02d:%02d"},
      {"За графіком: можливе відключення", "По графику: возможное отключение",
       "On schedule: possible outage"}};
  int slot = minute / usp_power_fact::SLOT_MINUTES;
  const Plan plan = log.plan_at(log.today(), slot);
  const char *format = TEXT[static_cast<int>(plan)][language < 3 ? language : 0];
  if (plan != Plan::OFF) return format;
  while (slot < usp_power_fact::SLOTS && log.plan_at(log.today(), slot) == plan) ++slot;
  const int end = slot * usp_power_fact::SLOT_MINUTES;
  char text[80];
  std::snprintf(text, sizeof(text), format, end / 60, end % 60);
  return text;
}

}  // namespace usp_power_silence
