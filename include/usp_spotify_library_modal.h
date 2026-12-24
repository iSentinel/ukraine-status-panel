#pragma once
// LCD "Library" window: the user's playlists or recently played tracks.
// A tap on a row plays that playlist or track on the active Spotify device.
//
// This file only draws what the Spotify worker already read; it never asks
// Spotify by itself. Lists are read when the window opens or a tab is tapped.
#include <usp_lcd_navigation_controller.h>
#include "usp_theme_paint.h"
#include "esphome/components/usp_spotify_auth/library_lists.h"
#include <array>
#include <cstdint>
#include <cstdio>
#if defined(USE_ESP32)
#include "esp_heap_caps.h"
#include <new>
#endif

namespace usp_spotify_library_modal {
namespace lists = usp_spotify_library_lists;
constexpr size_t ROWS = lists::MAX_ROWS;
/// A shown list is used for "play" for this long; then it must be read again.
constexpr uint32_t LIST_TTL_MS = 120000;

struct Widgets {
  lv_obj_t *title, *status, *playlists, *recent, *close;
  std::array<lv_obj_t *, ROWS> rows{};
};

/// The list on screen, kept so that a tap plays exactly the row that was shown.
struct Runtime {
  lists::List list{};
  lists::List shown{};
  uint32_t shown_at{0};
};

/// One shared copy, in PSRAM on the panel so it does not use the main stack.
inline Runtime *runtime() {
#if defined(USE_ESP32)
  static Runtime *value = []() -> Runtime * {
    void *memory = heap_caps_calloc(1, sizeof(Runtime), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    return memory ? new (memory) Runtime{} : nullptr;
  }();
  return value;
#else
  static Runtime value{};
  return &value;
#endif
}

inline const char *pick(unsigned lang, const char *ua, const char *ru, const char *en) {
  return lang == 1 ? ru : (lang == 2 ? en : ua);
}

/// Address of a shown row, or nullptr when the row is empty or too old.
inline const char *row_uri(const Runtime &state, uint8_t index, uint32_t now) {
  if (index >= state.shown.count || uint32_t(now - state.shown_at) >= LIST_TTL_MS) return nullptr;
  const char *uri = state.shown.rows[index].uri.data();
  return lists::playable_uri(uri) ? uri : nullptr;
}

/// Show which tab is selected (blue), only redrawing when it changes.
inline void tab_color(lv_obj_t *button, bool selected) {
  const lv_color_t wanted = usp_theme_paint::fill(selected ? 0x2563EB : 0x16263A);
  if (!lv_color_eq(lv_obj_get_style_bg_color(button, LV_PART_MAIN), wanted))
    lv_obj_set_style_bg_color(button, wanted, LV_PART_MAIN);
}

/// Status line under the title.
inline const char *status_text(const lists::List &list, bool loaded, unsigned lang) {
  if (list.needs_sign_in)
    return pick(lang, "Увійдіть у Spotify ще раз, щоб бачити це",
                "Войдите в Spotify ещё раз, чтобы видеть это", "Sign in to Spotify again to see this");
  if (!loaded) return pick(lang, "Завантаження...", "Загрузка...", "Loading...");
  if (!list.valid) return pick(lang, "Не вдалося отримати список", "Не удалось получить список", "Could not get the list");
  if (list.count == 0) return pick(lang, "Список порожній", "Список пуст", "The list is empty");
  return pick(lang, "Натисніть, щоб увімкнути", "Нажмите, чтобы включить", "Tap to play");
}

/// Draw the window. `kind` is the selected tab; `updated_at` is 0 before the first read.
inline void present(Runtime *state, const Widgets &w, lists::Kind kind, uint32_t updated_at,
                    uint32_t now, unsigned lang) {
  if (state == nullptr) return;
  lang = lang < 3 ? lang : 0;
  usp_lcd_navigation::label_text(w.title, pick(lang, "Бібліотека Spotify", "Библиотека Spotify", "Spotify library"));
  usp_lcd_navigation::button_text(w.playlists, pick(lang, "Плейлисти", "Плейлисты", "Playlists"));
  usp_lcd_navigation::button_text(w.recent, pick(lang, "Нещодавні", "Недавние", "Recent"));
  usp_lcd_navigation::button_text(w.close, pick(lang, "Закрити", "Закрыть", "Close"));
  tab_color(w.playlists, kind == lists::Kind::PLAYLISTS);
  tab_color(w.recent, kind == lists::Kind::RECENT);
  const auto &list = state->list;
  const bool loaded = updated_at != 0 && list.kind == kind;
  usp_lcd_navigation::label_text(w.status, status_text(list, loaded, lang));
  state->shown = loaded ? list : lists::List{};
  state->shown_at = now;
  for (size_t i = 0; i < ROWS; ++i) {
    const bool visible = i < state->shown.count;
    usp_lcd_navigation::hidden(w.rows[i], !visible);
    if (!visible) continue;
    const auto &row = state->shown.rows[i];
    char text[lists::MAX_NAME + lists::MAX_SUBTITLE + 8]{};
    if (row.subtitle[0] != 0) std::snprintf(text, sizeof(text), "%s · %s", row.name.data(), row.subtitle.data());
    else std::snprintf(text, sizeof(text), "%s", row.name.data());
    usp_lcd_navigation::button_text(w.rows[i], text);
  }
}
}  // namespace usp_spotify_library_modal
