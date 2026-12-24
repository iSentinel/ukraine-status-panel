#pragma once
// UA/RU/EN texts of the quick settings shade.
// Row order: 0 = Ukrainian, 1 = Russian, 2 = English (same as ui_language).
// The fonts already contain every letter used here.
namespace usp_quick_shade_text {

enum class Label : unsigned {
  TITLE = 0,
  CLOSE,
  SOUND,
  ON,
  OFF,
  NAVIGATION,
  NAV_BUTTONS,
  NAV_SWIPES,
  PAGE_EFFECT,
  EFFECT_NONE,
  EFFECT_SLIDE,
  SETTINGS,
  ALL_OPTIONS,
  BRIGHTNESS,
  NIGHT,
  COUNT
};

constexpr unsigned kCount = static_cast<unsigned>(Label::COUNT);

inline constexpr const char *LABELS[3][kCount] = {
  {"Швидкі налаштування", "Закрити", "Звук", "Увімкнено", "Вимкнено",
   "Навігація", "Кнопки", "Свайпи", "Листання", "Без ефекту", "Зсув",
   "Налаштування", "Усі параметри", "Яскравість", "Нічний режим"},
  {"Быстрые настройки", "Закрыть", "Звук", "Включён", "Выключен",
   "Навигация", "Кнопки", "Свайпы", "Листание", "Без эффекта", "Сдвиг",
   "Настройки", "Все параметры", "Яркость", "Ночной режим"},
  {"Quick settings", "Close", "Sound", "On", "Off",
   "Navigation", "Buttons", "Swipes", "Page turn", "No effect", "Slide",
   "Settings", "All options", "Brightness", "Night mode"},
};

/** Map any unknown language number to English. */
constexpr unsigned language_index(unsigned language) {
  return language < 2 ? language : 2;
}

/** Return one text; an unknown key gives an empty string. */
constexpr const char *label(unsigned language, Label key) {
  const auto index = static_cast<unsigned>(key);
  return index < kCount ? LABELS[language_index(language)][index] : "";
}

}  // namespace usp_quick_shade_text
