#pragma once

// Calm look for the bottom navigation buttons (design item E5).
//
// Inactive buttons blend into the background with grey text. The active
// button is a little lighter, has white text and a thin blue line along
// its bottom edge. The line is drawn as a bottom-only border, so no extra
// LVGL objects or memory are needed.
//
// Glass theme: the whole bar is one floating capsule (see capsule()). The
// active button is a lighter pill with white text, the other buttons are
// clear, and a button lights up the same way while it is pressed.

#include "lvgl.h"
#include "usp_theme_paint.h"

namespace usp_nav_style {

inline constexpr uint32_t kIdleFill = 0x0C1828;    // same as cards
inline constexpr uint32_t kActiveFill = 0x16263A;  // one step lighter
inline constexpr uint32_t kIdleText = 0x91A8B2;    // secondary text
inline constexpr uint32_t kActiveText = 0xF8FAFC;  // primary text
inline constexpr uint32_t kMarker = 0x3B82F6;      // selection blue
inline constexpr int32_t kMarkerWidth = 4;         // px
inline constexpr uint8_t kPillOpa = 56;            // Glass pill: about 22 % white

/// Colours the button text and its label.
inline void set_text(lv_obj_t *button, lv_color_t text) {
  lv_obj_set_style_text_color(button, text, LV_PART_MAIN);
  // The project theme gives labels their own white color, so the button's
  // text label does not inherit it; color the label directly as well.
  lv_obj_t *label = lv_obj_get_child(button, 0);
  if (label != nullptr) lv_obj_set_style_text_color(label, text, LV_PART_MAIN);
}

/// Glass: a light pill when active or pressed, clear otherwise.
inline void apply_glass(lv_obj_t *button, bool active) {
  lv_obj_set_style_bg_color(button, lv_color_white(), LV_PART_MAIN);
  const uint8_t opa = active ? kPillOpa : static_cast<uint8_t>(LV_OPA_TRANSP);
  lv_obj_set_style_bg_opa(button, opa, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(button, kPillOpa, LV_STATE_PRESSED);
  lv_obj_set_style_radius(button, LV_RADIUS_CIRCLE, LV_PART_MAIN);
  lv_obj_set_style_border_width(button, 0, LV_PART_MAIN);
  set_text(button, usp_theme_paint::text(active ? kActiveText : kIdleText));
}

/// Paints one navigation button as active or inactive.
inline void apply(lv_obj_t *button, bool active) {
  if (button == nullptr) return;
  if (usp_theme::active() == usp_theme::Theme::GLASS) {
    apply_glass(button, active);
    return;
  }
  lv_obj_set_style_bg_color(button, usp_theme_paint::fill(active ? kActiveFill : kIdleFill),
                            LV_PART_MAIN);
  set_text(button, usp_theme_paint::text(active ? kActiveText : kIdleText));
  lv_obj_set_style_border_side(button, LV_BORDER_SIDE_BOTTOM, LV_PART_MAIN);
  lv_obj_set_style_border_color(button, lv_color_hex(kMarker), LV_PART_MAIN);
  lv_obj_set_style_border_width(button, active ? kMarkerWidth : 0, LV_PART_MAIN);
}

/// Glass: turns the navigation bar into one floating capsule with the same
/// tint and light edge as the cards.
inline void capsule(lv_obj_t *bar) {
  using usp_theme::Kind;
  if (bar == nullptr) return;
  const auto theme = usp_theme::active();
  const auto fill = usp_theme::paint(theme, Kind::FILL, usp_theme::kCardFill, LV_OPA_COVER);
  const auto edge = usp_theme::paint(theme, Kind::LINE, usp_theme::kCardLine, LV_OPA_COVER);
  lv_obj_set_style_bg_color(bar, lv_color_hex(fill.color), LV_PART_MAIN);
  lv_obj_set_style_bg_opa(bar, fill.opa, LV_PART_MAIN);
  lv_obj_set_style_radius(bar, LV_RADIUS_CIRCLE, LV_PART_MAIN);
  lv_obj_set_style_border_width(bar, 1, LV_PART_MAIN);
  lv_obj_set_style_border_color(bar, lv_color_hex(edge.color), LV_PART_MAIN);
  lv_obj_set_style_border_opa(bar, edge.opa, LV_PART_MAIN);
  // Draw the edge after the buttons, so the active pill does not cover it.
  lv_obj_set_style_border_post(bar, true, LV_PART_MAIN);
}

}  // namespace usp_nav_style
