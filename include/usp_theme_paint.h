#pragma once
// Colours for code that paints widgets while the panel runs.
// Pass the Classic colour; in another theme the matching colour comes back
// (see usp_theme.h). Colours without a theme role come back unchanged.

#include <cstdint>

#include "usp_theme.h"

namespace usp_theme_paint {

using usp_theme::Kind;

/** Background colour in the active theme. */
inline lv_color_t fill(uint32_t classic) {
  return lv_color_hex(usp_theme::color(usp_theme::active(), Kind::FILL, classic));
}

/** Text colour in the active theme. */
inline lv_color_t text(uint32_t classic) {
  return lv_color_hex(usp_theme::color(usp_theme::active(), Kind::TEXT, classic));
}

/** Outline colour in the active theme. */
inline lv_color_t line(uint32_t classic) {
  return lv_color_hex(usp_theme::color(usp_theme::active(), Kind::LINE, classic));
}

/** Text colour in the active theme as 0xRRGGBB (for usp_lcd_navigation::label_color). */
inline uint32_t text_rgb(uint32_t classic) {
  return usp_theme::color(usp_theme::active(), Kind::TEXT, classic);
}

}  // namespace usp_theme_paint
