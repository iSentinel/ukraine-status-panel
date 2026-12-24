#pragma once
// LCD "Library" window: the user's playlists or recently played tracks.
// A tap on a row plays that playlist or track on the active Spotify device.
//
// This file only draws what the Spotify worker already read; it never asks
// Spotify by itself. Lists are read when the window opens or a tab is tapped.
#include <usp_lcd_navigation_controller.h>
#include "usp_theme_paint.h"
#include "esphome/components/usp_spotify_auth/library_covers.h"
#include "esphome/components/usp_spotify_auth/library_lists.h"
#include "src/misc/cache/instance/lv_image_cache.h"
#include <array>
#include <cstdint>
#include <cstring>
#if defined(USE_ESP32)
#include "esp_heap_caps.h"
#include <new>
#endif

namespace usp_spotify_library_modal {
namespace lists = usp_spotify_library_lists;
namespace covers = usp_spotify_library_covers;
constexpr size_t ROWS = lists::MAX_ROWS;
/// A shown list is used for "play" for this long; then it must be read again.
constexpr uint32_t LIST_TTL_MS = 120000;

/// Colours of the tile with a letter, shown until the cover is loaded.
constexpr uint32_t TILE_COLORS[] = {0x7C3AED, 0x0E7490, 0xB45309, 0x1D4ED8,
                                    0x15803D, 0xBE185D, 0x4D7C0F, 0xB91C1C};
constexpr uint32_t PLAYING_LINE = 0x22C55E;  // outline of the playing card
constexpr uint32_t PLAYING_TEXT = 0x4ADE80;

struct Widgets {
  lv_obj_t *title, *status, *playlists, *recent, *close;
  std::array<lv_obj_t *, ROWS> rows{};  // cards, see widgets/spotify_library_card.yaml
};

/// What plays now; both addresses are empty when nothing plays.
struct Playing {
  const char *track, *playlist;
};

/// Loaded covers. The pixels belong to the screen task only.
struct Pictures {
  std::array<uint64_t, covers::SLOTS> keys{};
  std::array<lv_image_dsc_t, covers::SLOTS> images{};
  std::array<lv_obj_t *, ROWS> widgets{};
  std::array<uint64_t, ROWS> names{}, authors{};  // texts on the cards now
  uint8_t *pixels{nullptr};
};

/// The list on screen, kept so that a tap plays exactly the row that was shown.
struct Runtime {
  lists::List list{};
  lists::List shown{};
  uint32_t shown_at{0};
  Pictures pictures{};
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

/// Set a label, leaving out characters the font does not have (such as emoji)
/// and repeated spaces, so no empty boxes appear. `shown` remembers the text,
/// because a shortened label ("...") cannot be compared with the full text.
inline void plain_text(lv_obj_t *label, const char *value, uint64_t *shown) {
  const uint64_t key = lists::detail::text_key(value);
  if (*shown == key) return;
  *shown = key;
  const auto *font = lv_obj_get_style_text_font(label, LV_PART_MAIN);
  char out[lists::MAX_NAME + 1]{};
  size_t used = 0;
  for (size_t at = 0; value[at] != 0;) {
    const auto first = static_cast<unsigned char>(value[at]);
    const size_t width = first < 0x80 ? 1 : first < 0xE0 ? 2 : first < 0xF0 ? 3 : 4;
    uint32_t code = width == 1 ? first : first & (0xFF >> (width + 1));
    for (size_t i = 1; i < width; ++i) code = code << 6 | (value[at + i] & 0x3F);
    lv_font_glyph_dsc_t glyph{};
    const bool known = lv_font_get_glyph_dsc(font, &glyph, code, 0) && !glyph.is_placeholder;
    const bool extra_space = code == ' ' && (used == 0 || out[used - 1] == ' ');
    if (known && !extra_space && used + width < sizeof(out)) {
      std::memcpy(out + used, value + at, width);
      used += width;
    }
    at += width;
  }
  lv_label_set_text(label, out);
}

/// Copy a cover from the Spotify worker into the screen's own memory.
inline void store_cover(Pictures *state, const covers::Picture &picture) {
  if (state->pixels == nullptr)
    state->pixels = static_cast<uint8_t *>(covers::allocate(covers::SLOTS * covers::PICTURE_BYTES));
  if (state->pixels == nullptr || picture.slot >= covers::SLOTS) return;
  auto &image = state->images[picture.slot];
  // An old cover in this place may still be on screen: take it off first.
  for (auto *widget : state->widgets)
    if (widget != nullptr && lv_image_get_src(widget) == &image) ::lv_image_set_src(widget, nullptr);
  lv_image_cache_drop(&image);
  uint8_t *target = state->pixels + picture.slot * covers::PICTURE_BYTES;
  std::memcpy(target, picture.bytes, covers::PICTURE_BYTES);
  image = {};
  image.header.magic = LV_IMAGE_HEADER_MAGIC;
  image.header.cf = LV_COLOR_FORMAT_RGB565A8;
  image.header.w = covers::EDGE;
  image.header.h = covers::EDGE;
  image.header.stride = covers::EDGE * 2;
  image.data_size = covers::PICTURE_BYTES;
  image.data = target;
  state->keys[picture.slot] = picture.key;
}

/// Loaded cover for a row, or nullptr while there is none.
inline const lv_image_dsc_t *find_cover(const Pictures &state, uint64_t key) {
  if (key == 0) return nullptr;
  for (size_t i = 0; i < state.keys.size(); ++i)
    if (state.keys[i] == key) return &state.images[i];
  return nullptr;
}

/// The picture widget is made on first use, on top of the letter.
inline lv_obj_t *cover_widget(Pictures *state, size_t row, lv_obj_t *tile) {
  auto *&widget = state->widgets[row];
  if (widget == nullptr) {
    widget = lv_image_create(tile);
    lv_obj_center(widget);
    // Same corners as the picture, whatever the theme.
    lv_obj_set_style_radius(tile, covers::CORNER, LV_PART_MAIN);
  }
  return widget;
}

/// Coloured tile with a letter, or the cover once it is loaded.
inline void present_tile(Pictures *state, size_t index, lv_obj_t *tile, const lists::Row &row) {
  auto *widget = cover_widget(state, index, tile);
  const auto *cover = find_cover(*state, row.cover_key);
  if (lv_image_get_src(widget) != cover) ::lv_image_set_src(widget, cover);
  usp_lcd_navigation::hidden(widget, cover == nullptr);
  auto *letter = lv_obj_get_child(tile, 0);
  usp_lcd_navigation::hidden(letter, cover != nullptr);
  const lv_opa_t opacity = cover != nullptr ? LV_OPA_TRANSP : LV_OPA_COVER;
  if (lv_obj_get_style_bg_opa(tile, LV_PART_MAIN) != opacity)
    lv_obj_set_style_bg_opa(tile, opacity, LV_PART_MAIN);
  // The colour depends on the address, so a playlist always looks the same.
  const auto color = lv_color_hex(TILE_COLORS[lists::detail::text_key(row.uri.data()) % 8]);
  if (!lv_color_eq(lv_obj_get_style_bg_color(tile, LV_PART_MAIN), color))
    lv_obj_set_style_bg_color(tile, color, LV_PART_MAIN);
  char text[3];
  lists::first_letter(row.name.data(), text);
  usp_lcd_navigation::label_text(letter, text);
}

/// One card: tile, name, and the author or "Playing now".
inline void present_card(Pictures *state, size_t index, lv_obj_t *card, const lists::Row &row,
                         bool playing, unsigned lang) {
  present_tile(state, index, lv_obj_get_child(card, 0), row);
  plain_text(lv_obj_get_child(card, 1), row.name.data(), &state->names[index]);
  auto *subtitle = lv_obj_get_child(card, 2);
  plain_text(subtitle, playing
      ? pick(lang, "Зараз грає", "Сейчас играет", "Playing now") : row.subtitle.data(), &state->authors[index]);
  usp_lcd_navigation::label_color(subtitle, playing ? PLAYING_TEXT : usp_theme_paint::text_rgb(0x91A8B2));
  const auto line = playing ? lv_color_hex(PLAYING_LINE) : usp_theme_paint::line(0x263D57);
  if (!lv_color_eq(lv_obj_get_style_border_color(card, LV_PART_MAIN), line))
    lv_obj_set_style_border_color(card, line, LV_PART_MAIN);
}

/// Draw the window. `kind` is the selected tab; `updated_at` is 0 before the first read.
inline void present(Runtime *state, const Widgets &w, lists::Kind kind, uint32_t updated_at,
                    const Playing &playing, uint32_t now, unsigned lang) {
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
    const char *current = kind == lists::Kind::RECENT ? playing.track : playing.playlist;
    present_card(&state->pictures, i, w.rows[i], row, std::strcmp(row.uri.data(), current) == 0, lang);
  }
}
}  // namespace usp_spotify_library_modal
