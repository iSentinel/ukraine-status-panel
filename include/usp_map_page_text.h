#pragma once

namespace usp_map_page_text {
enum class Label : unsigned {
  PAGE_TITLE = 0,
  COUNTRY = 1,
  REGIONAL_MAP = 2,
  LAYER_PLACEHOLDER = 3,
  SELECTED_REGION = 4,
  KYIV = 5,
  THREAT = 6,
  TEMPERATURE = 7
};
inline constexpr const char *LABELS[3][8] = {
  {"Мапа тривог", "Україна", "Мапа регіонів", "Дані буде підключено", "Обраний регіон", "Київ", "Загроза", "Температура"},
  {"Карта тревог", "Украина", "Карта регионов", "Данные будут подключены", "Выбранный регион", "Киев", "Угроза", "Температура"},
  {"Alert map", "Ukraine", "Regional map", "Data layer will be connected", "Selected region", "Kyiv", "Threat", "Temperature"}
};
struct TextRef {
  const char *value;
  constexpr const char *c_str() const { return value; }
};
// Unknown languages use the existing Ukrainian fallback.
constexpr unsigned language_index(unsigned language) {
  return language < 3 ? language : 0;
}
constexpr TextRef label(unsigned language, Label key) {
  const auto index = static_cast<unsigned>(key);
  return {index < 8 ? LABELS[language_index(language)][index] : ""};
}
}  // namespace usp_map_page_text
