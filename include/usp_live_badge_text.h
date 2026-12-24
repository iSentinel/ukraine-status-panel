#pragma once
namespace usp_live_badge_text {
enum class Label : unsigned { NO_DATA = 0, LIVE = 1, STALE = 2, PARTIAL = 3 };
inline constexpr const char *LABELS[3][4] = {
  {"Немає даних", "Актуально", "Застаріло", "Неповні дані"},
  {"Нет данных", "Актуально", "Устарело", "Неполные данные"},
  {"No data", "Live", "Stale", "Partial data"}
};
// The existing badge uses English for every language other than0/1.
constexpr unsigned language_index(unsigned language) {
  return language < 2 ? language : 2;
}
constexpr const char *label(unsigned language, Label key) {
  const auto index = static_cast<unsigned>(key);
  return index < 4 ? LABELS[language_index(language)][index] : "";
}
}  // namespace usp_live_badge_text
