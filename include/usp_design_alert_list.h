#pragma once
// E4: the "Active alerts" list on the Home screen.
//
// Rules, in plain words:
//  * The selected (own) region always comes first when it has an alert, and
//    it shows how long the alert has lasted.
//  * The card has three rows. When more regions have alerts than fit, the
//    last row says "+N more" instead of silently cutting the list.
//  * With no alerts the first row says so and the other rows are empty.
//  * If some region has no confirmed state, the first row says that the data
//    is incomplete: it must never read as an all-clear.
//
// Region and threat names come from the caller (usp_map_touch and
// usp_alert_rows), so this file stays free of map and image code.

#include <cstddef>
#include <cstdio>
#include <string>

namespace usp_design_alert_list {

constexpr size_t kRows = 3;

/** Texts of the three rows and whether row 0 is the own region. */
struct Rows {
  std::string text[kRows];
  bool own_first{false};
};

/** True for every normalized state that means an alert (not 0 or 1). */
constexpr bool is_alert(int state) { return state != 0 && state != 1; }

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

inline std::string none_text(unsigned language) {
  static const char *const kNone[3] = {"Немає активних тривог",
                                       "Нет активных тревог",
                                       "No active alerts"};
  return kNone[lang(language)];
}

/** Used when no alert is known but some regions have no confirmed state. */
inline std::string incomplete_text(unsigned language) {
  static const char *const kIncomplete[3] = {"Немає повних даних",
                                             "Нет полных данных",
                                             "Incomplete data"};
  return kIncomplete[lang(language)];
}

/** "+N more regions" in the current language. */
inline std::string more_text(size_t count, unsigned language) {
  static const char *const kMore[3] = {"Ще %u обл. з тривогою",
                                       "Ещё %u обл. с тревогой",
                                       "+%u more regions"};
  char text[48];
  std::snprintf(text, sizeof(text), kMore[lang(language)],
                static_cast<unsigned>(count));
  return text;
}

/**
 * Build the rows.
 *
 * states    - normalized alert state per region index (map order).
 * count     - number of entries in `states` (25 on this panel).
 * own       - index of the selected region, or a value >= count if unknown.
 * language  - 0 = UA, 1 = RU, other = EN.
 * name      - callable: index -> region name.
 * kind      - callable: state -> threat name.
 * lasting   - duration text for the own region ("" when unknown).
 */
template<typename Name, typename Kind>
Rows build(const int *states, size_t count, size_t own, unsigned language,
           Name name, Kind kind, const std::string &lasting) {
  // Alert regions in map order, own region moved to the front.
  size_t order[32];
  size_t total = 0;
  const bool own_alert = own < count && is_alert(states[own]);
  if (own_alert) order[total++] = own;
  for (size_t index = 0; index < count && total < 32; ++index) {
    if (index != own && is_alert(states[index])) order[total++] = index;
  }
  Rows rows;
  rows.own_first = own_alert;
  if (total == 0) {
    bool unconfirmed = false;
    for (size_t index = 0; index < count; ++index)
      unconfirmed = unconfirmed || states[index] == 0;
    rows.text[0] = unconfirmed ? incomplete_text(language) : none_text(language);
    return rows;
  }
  const size_t shown = total > kRows ? kRows - 1 : total;
  for (size_t row = 0; row < shown; ++row) {
    const size_t index = order[row];
    rows.text[row] = std::string(name(index)) + " · " + kind(states[index]);
    if (row == 0 && own_alert && !lasting.empty())
      rows.text[row] += " · " + lasting;
  }
  if (total > kRows) rows.text[kRows - 1] = more_text(total - shown, language);
  return rows;
}

}  // namespace usp_design_alert_list
