#pragma once
// Paint already-built LVGL screens in the chosen theme (see usp_theme.h).
//
// Called once at start-up, after every page exists. It walks each object
// and its children and rewrites only styles that the YAML set directly on
// the object ("local" styles). Nothing is moved or resized.

#include <cstdint>

#include "usp_theme.h"
#include "usp_theme_paint.h"

namespace usp_theme_apply {

using usp_theme::Kind;
using usp_theme::Theme;

/** Part and state as one selector (explicit casts keep C++20 quiet). */
constexpr lv_style_selector_t selector(uint32_t part, uint32_t state) {
  return static_cast<lv_style_selector_t>(part | state);
}

inline constexpr lv_style_selector_t kNormal = selector(LV_PART_MAIN, LV_STATE_DEFAULT);

// Parts and states whose colours the YAML sets (normal, pressed, checked,
// slider bar and knob, dropdown items).
inline constexpr lv_style_selector_t SELECTORS[] = {
  kNormal, selector(LV_PART_MAIN, LV_STATE_PRESSED), selector(LV_PART_MAIN, LV_STATE_CHECKED),
  selector(LV_PART_INDICATOR, LV_STATE_DEFAULT), selector(LV_PART_KNOB, LV_STATE_DEFAULT),
  selector(LV_PART_ITEMS, LV_STATE_DEFAULT), selector(LV_PART_SELECTED, LV_STATE_DEFAULT),
};

/** Read a style value set directly on the object; false when there is none. */
inline bool local(lv_obj_t *obj, lv_style_prop_t prop, lv_style_selector_t sel,
                  lv_style_value_t *out) {
  // LVGL answers "found" with 1 (the result type differs between versions).
  return static_cast<int>(lv_obj_get_local_style_prop(obj, prop, out, sel)) != 0;
}

/** Opacity to start from: the local value, else what the object shows now. */
inline uint8_t opacity(lv_obj_t *obj, lv_style_prop_t prop, lv_style_selector_t sel) {
  lv_style_value_t v;
  if (local(obj, prop, sel, &v)) return static_cast<uint8_t>(v.num);
  if (sel != kNormal) return usp_theme::kOpaque;
  return prop == LV_STYLE_BG_OPA ? lv_obj_get_style_bg_opa(obj, LV_PART_MAIN)
                                 : lv_obj_get_style_border_opa(obj, LV_PART_MAIN);
}

/** Swap one colour property and, if given, its opacity property. */
inline void swap(lv_obj_t *obj, Theme theme, Kind kind, lv_style_prop_t color_prop,
                 lv_style_prop_t opa_prop, lv_style_selector_t sel) {
  lv_style_value_t v;
  if (!local(obj, color_prop, sel, &v)) return;
  const uint32_t classic = lv_color_to_u32(v.color) & 0xFFFFFFU;
  const uint8_t old_opa = opa_prop == LV_STYLE_PROP_INV
      ? usp_theme::kOpaque : opacity(obj, opa_prop, sel);
  const auto p = usp_theme::paint(theme, kind, classic, old_opa);
  if (p.color == classic && p.opa == old_opa) return;
  v.color = lv_color_hex(p.color);
  lv_obj_set_local_style_prop(obj, color_prop, v, sel);
  if (opa_prop != LV_STYLE_PROP_INV && p.opa != old_opa) {
    lv_style_value_t o;
    o.num = p.opa;
    lv_obj_set_local_style_prop(obj, opa_prop, o, sel);
  }
}

/** Rounder corners on the normal state only. */
inline void round_corners(lv_obj_t *obj, Theme theme) {
  lv_style_value_t v;
  if (!local(obj, LV_STYLE_RADIUS, kNormal, &v)) return;
  const int32_t r = usp_theme::radius(theme, v.num);
  if (r == v.num) return;
  v.num = r;
  lv_obj_set_local_style_prop(obj, LV_STYLE_RADIUS, v, kNormal);
}

/**
 * Theme the colours of one object (not its children). Safe to repeat:
 * theme colours are never Classic colours, so a second call changes
 * nothing. Use it after shared code has painted Classic colours again.
 */
inline void recolor(lv_obj_t *obj, Theme theme) {
  for (const auto sel : SELECTORS) {
    swap(obj, theme, Kind::FILL, LV_STYLE_BG_COLOR, LV_STYLE_BG_OPA, sel);
    swap(obj, theme, Kind::LINE, LV_STYLE_BORDER_COLOR, LV_STYLE_BORDER_OPA, sel);
    swap(obj, theme, Kind::TEXT, LV_STYLE_TEXT_COLOR, LV_STYLE_PROP_INV, sel);
  }
}

/** Theme one object (not its children): colours and corners. Once only. */
inline void object(lv_obj_t *obj, Theme theme) {
  recolor(obj, theme);
  // Not repeatable: a Glass radius of 16 would grow again to 24.
  round_corners(obj, theme);
}

/** Page background: dark blue for Glass, dark grey for Tiles. */
inline void screen(lv_obj_t *page, Theme theme) {
  if (page == nullptr || page == lv_layer_top() || theme == Theme::CLASSIC) return;
  const auto p = usp_theme::paint(theme, Kind::FILL, usp_theme::kPageFill, usp_theme::kOpaque);
  lv_obj_set_style_bg_color(page, lv_color_hex(p.color), LV_PART_MAIN);
  lv_obj_set_style_bg_opa(page, LV_OPA_COVER, LV_PART_MAIN);
}

/**
 * Draw a surface in one exact colour, without transparency.
 * Used for the surfaces under the map pictures. A map picture has no
 * transparency, so the surface must have exactly the picture's background
 * colour, or a darker rectangle shows around the map. Classic keeps the
 * look from the YAML and is not touched.
 */
inline void flatten(lv_obj_t *obj, Theme theme, uint32_t color) {
  if (obj == nullptr || theme == Theme::CLASSIC) return;
  lv_obj_set_style_bg_color(obj, lv_color_hex(color), LV_PART_MAIN);
  lv_obj_set_style_bg_opa(obj, LV_OPA_COVER, LV_PART_MAIN);
}

/** Theme an object and everything inside it. Returns how many were visited. */
inline uint32_t tree(lv_obj_t *root, Theme theme) {
  if (root == nullptr || theme == Theme::CLASSIC) return 0;
  object(root, theme);
  uint32_t count = 1;
  const uint32_t children = lv_obj_get_child_count(root);
  for (uint32_t i = 0; i < children; ++i)
    count += tree(lv_obj_get_child(root, static_cast<int32_t>(i)), theme);
  return count;
}

}  // namespace usp_theme_apply
