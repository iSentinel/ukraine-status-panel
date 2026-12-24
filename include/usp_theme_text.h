#pragma once
// UA/RU/EN texts of the theme choice in Settings → System.
// Row order: 0 = Ukrainian, 1 = Russian, 2 = English (same as ui_language).

namespace usp_theme_text {

enum class Label : unsigned { TITLE = 0, CLASSIC, GLASS, TILES, RESTARTING, COUNT };

constexpr unsigned kCount = static_cast<unsigned>(Label::COUNT);

inline constexpr const char *LABELS[3][kCount] = {
  {"Тема оформлення", "Класика", "Скло", "Плитки", "Тему змінено, перезапуск…"},
  {"Тема оформления", "Классика", "Стекло", "Плитки", "Тема изменена, перезапуск…"},
  {"Theme", "Classic", "Glass", "Tiles", "Theme changed, restarting…"},
};

/** One text; an unknown language gives English, an unknown key "". */
constexpr const char *label(unsigned language, Label key) {
  const auto index = static_cast<unsigned>(key);
  return index < kCount ? LABELS[language < 2 ? language : 2][index] : "";
}

/** Button caption for theme number 0..2. */
constexpr const char *theme_name(unsigned language, unsigned theme) {
  return label(language, static_cast<Label>(theme < 3 ? theme + 1 : 1));
}

}  // namespace usp_theme_text
