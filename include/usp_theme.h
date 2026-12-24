#pragma once
// Panel themes: Classic (the original look), Glass and Tiles.
//
// The screens are written once in YAML with the Classic colours. A theme
// does not move anything; it only swaps colours, transparency and corner
// radius. The rules here are plain data so they can be tested on a PC:
//  * Every Classic colour that plays a role (screen, card, control, line,
//    accent, muted text) has a replacement in each theme.
//  * Colours without a role (alert red, drone yellow, power green, ...)
//    keep their meaning and stay the same in every theme.
//  * The theme is applied once at start-up (see usp_theme_apply.h), so a
//    change of theme restarts the panel.

#include <cstddef>
#include <cstdint>

namespace usp_theme {

enum class Theme : uint8_t { CLASSIC = 0, GLASS = 1, TILES = 2 };
enum class Kind : uint8_t { FILL, TEXT, LINE };

constexpr uint8_t kThemeCount = 3;
constexpr uint8_t kOpaque = 255;

// Classic colours of the main surfaces.
inline constexpr uint32_t kPageFill = 0x07111F;  // screen background
inline constexpr uint32_t kCardFill = 0x0C1828;  // card
inline constexpr uint32_t kCardLine = 0x263D57;  // card outline

/** How one surface looks: colour and opacity (0..255). */
struct Paint {
  uint32_t color;
  uint8_t opa;
};

/** One Classic colour and what it becomes in Glass and in Tiles. */
struct Rule {
  Kind kind;
  uint32_t classic;
  Paint glass;
  Paint tiles;
};

// Glass: translucent light-blue panes over a flat dark blue screen. The
// screen has no gradient: this 16-bit display would show it as bands.
// Tiles: solid, slightly warmer greys, no outlines.
inline constexpr Rule RULES[] = {
  // Screen background.
  {Kind::FILL, kPageFill, {0x0B1530, kOpaque}, {0x0E1116, kOpaque}},
  // Cards.
  {Kind::FILL, kCardFill, {0x22305A, 168}, {0x1A1F27, kOpaque}},
  // Controls and inactive buttons on cards.
  {Kind::FILL, 0x16263A, {0x34477A, 150}, {0x252B35, kOpaque}},
  {Kind::FILL, 0x263D57, {0x41558C, 170}, {0x2F3642, kOpaque}},
  {Kind::FILL, 0x14253A, {0x2C3C6A, 160}, {0x20252E, kOpaque}},
  // Main accent (selected tab, primary button).
  {Kind::FILL, 0x2563EB, {0x3B82F6, 215}, {0x3B82F6, kOpaque}},
  // Outlines stay opaque, so a coloured outline that code sets later (for
  // example the blue edge of a selected button) is always fully visible.
  // Glass: a light edge (white at 18 % and 27 % over a glass card).
  // Tiles: the card colour itself, so cards show no outline.
  {Kind::LINE, kCardLine, {0x434E6C, kOpaque}, {0x1A1F27, kOpaque}},
  {Kind::LINE, 0x52677D, {0x59627D, kOpaque}, {0x2F3642, kOpaque}},
  // Secondary text.
  {Kind::TEXT, 0x90A4B8, {0xB9C6E0, kOpaque}, {0x9AA4B2, kOpaque}},
  {Kind::TEXT, 0x91A8B2, {0xB9C6E0, kOpaque}, {0x9AA4B2, kOpaque}},
  {Kind::TEXT, 0x94A3B8, {0xB9C6E0, kOpaque}, {0x9AA4B2, kOpaque}},
  {Kind::TEXT, 0x64748B, {0x8E9BBA, kOpaque}, {0x7B8594, kOpaque}},
};

/** Keep a stored theme number valid (unknown numbers mean Classic). */
constexpr Theme sanitize(uint8_t value) {
  return value < kThemeCount ? static_cast<Theme>(value) : Theme::CLASSIC;
}

/** The look of a Classic colour in `theme`; unknown colours stay as they are. */
constexpr Paint paint(Theme theme, Kind kind, uint32_t classic, uint8_t opa) {
  if (theme == Theme::CLASSIC) return {classic, opa};
  for (const auto &rule : RULES) {
    if (rule.kind != kind || rule.classic != classic) continue;
    const Paint &p = theme == Theme::GLASS ? rule.glass : rule.tiles;
    // A see-through Classic surface stays see-through.
    return {p.color, opa == kOpaque ? p.opa : opa};
  }
  return {classic, opa};
}

/** Just the colour, for code that paints a widget at run time. */
constexpr uint32_t color(Theme theme, Kind kind, uint32_t classic) {
  return paint(theme, kind, classic, kOpaque).color;
}


/** Rounder corners for Glass and Tiles; small radii (bars, dots) stay. */
constexpr int32_t radius(Theme theme, int32_t classic) {
  if (theme == Theme::CLASSIC || classic < 8 || classic > 16) return classic;
  return theme == Theme::GLASS ? classic + 8 : classic + 4;
}

/** The theme in use since start-up (set once, before the screens are painted). */
inline Theme &active() {
  static Theme theme = Theme::CLASSIC;
  return theme;
}

/** Stored names for the Web UI select. */
inline constexpr const char *NAMES[kThemeCount] = {"Classic", "Glass", "Tiles"};

/** Theme number from its Web UI name; unknown names mean Classic. */
inline uint8_t from_name(const char *name) {
  for (uint8_t i = 0; i < kThemeCount; ++i) {
    const char *a = NAMES[i];
    const char *b = name;
    while (*a != '\0' && *a == *b) { ++a; ++b; }
    if (*a == '\0' && *b == '\0') return i;
  }
  return 0;
}

}  // namespace usp_theme
