#pragma once
/** One plain line for each data source: is its data fresh, old or missing. */

#include <cstdint>
#include <string>

namespace usp_source_report {

enum class State : uint8_t { OFF, NONE, OLD, RETRY, FRESH };

/** valid: there is data; stale: it is too old; last_ok: the last try worked. */
constexpr State classify(bool enabled, bool valid, bool stale, bool last_ok) {
  if (!enabled) return State::OFF;
  if (!valid) return State::NONE;
  if (stale) return State::OLD;
  return last_ok ? State::FRESH : State::RETRY;
}

inline const char *state_text(State state, uint8_t language) {
  static constexpr const char *const TEXT[5][3] = {
      {"вимкнено", "выключено", "off"},
      {"немає даних", "нет данных", "no data"},
      {"дані застаріли", "данные устарели", "old data"},
      {"остання спроба не вдалася", "последняя попытка не удалась", "last try failed"},
      {"дані свіжі", "данные свежие", "up to date"}};
  return TEXT[static_cast<uint8_t>(state)][language < 3 ? language : 0];
}

/** "Name: state · detail"; lines are separated so that each stands alone. */
inline void add(std::string *report, const char *name, State state,
                const std::string &detail, uint8_t language) {
  if (!report->empty()) *report += '\n';
  *report += name;
  *report += ": ";
  *report += state_text(state, language);
  if (state >= State::OLD && !detail.empty()) *report += " · " + detail;
}

/** Short age of the data, for example "40 с" or "3 хв". */
inline std::string age(uint32_t seconds, uint8_t language) {
  static constexpr const char *const UNIT[3][3] = {
      {" с", " с", " s"}, {" хв", " мин", " min"}, {" год", " ч", " h"}};
  const uint8_t lang = language < 3 ? language : 0;
  if (seconds < 60) return std::to_string(seconds) + UNIT[0][lang];
  if (seconds < 3600) return std::to_string(seconds / 60) + UNIT[1][lang];
  return std::to_string(seconds / 3600) + UNIT[2][lang];
}

}  // namespace usp_source_report
