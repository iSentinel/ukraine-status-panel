// Host checks for the panel themes (include/usp_theme*.h).
#include <cstdio>
#include <cstring>
#include <set>

#include "lvgl.h"
#include "usp_theme.h"
#include "usp_theme_apply.h"
#include "usp_theme_paint.h"
#include "usp_theme_text.h"
#include "usp_nav_style.h"

static int failures = 0;
#define CHECK(x) do { if (!(x)) { std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #x); ++failures; } } while (0)

using usp_theme::Kind;
using usp_theme::Theme;

static void test_rules() {
  CHECK(usp_theme::sanitize(9) == Theme::CLASSIC);
  CHECK(usp_theme::sanitize(1) == Theme::GLASS);
  // Classic never changes anything.
  CHECK(usp_theme::paint(Theme::CLASSIC, Kind::FILL, 0x0C1828, 255).color == 0x0C1828);
  // Known roles change, unknown colours (alert red) do not.
  CHECK(usp_theme::color(Theme::GLASS, Kind::FILL, 0x0C1828) != 0x0C1828);
  CHECK(usp_theme::color(Theme::TILES, Kind::FILL, 0x0C1828) == 0x1A1F27);
  CHECK(usp_theme::color(Theme::GLASS, Kind::FILL, 0xDC2626) == 0xDC2626);
  // A see-through Classic surface stays see-through; a solid card turns glassy.
  CHECK(usp_theme::paint(Theme::GLASS, Kind::FILL, 0x0C1828, 0).opa == 0);
  CHECK(usp_theme::paint(Theme::GLASS, Kind::FILL, 0x0C1828, 255).opa < 255);
  // Outlines stay opaque, so a blue outline set later is fully visible.
  CHECK(usp_theme::paint(Theme::TILES, Kind::LINE, 0x263D57, 255).opa == 255);
  CHECK(usp_theme::paint(Theme::GLASS, Kind::LINE, 0x52677D, 255).opa == 255);
  CHECK(usp_theme::color(Theme::TILES, Kind::LINE, usp_theme::kCardLine) ==
        usp_theme::color(Theme::TILES, Kind::FILL, usp_theme::kCardFill));
  // Every Classic colour has one rule per kind.
  std::set<std::pair<int, uint32_t>> seen;
  for (const auto &r : usp_theme::RULES)
    CHECK(seen.insert({static_cast<int>(r.kind), r.classic}).second);
  CHECK(usp_theme::radius(Theme::GLASS, 12) == 20);
  CHECK(usp_theme::radius(Theme::TILES, 12) == 16);
  CHECK(usp_theme::radius(Theme::GLASS, 2) == 2);
  CHECK(usp_theme::from_name("Tiles") == 2 && usp_theme::from_name("Glas") == 0);
}

static void test_texts() {
  for (unsigned lang = 0; lang < 4; ++lang)
    for (unsigned key = 0; key < usp_theme_text::kCount; ++key)
      CHECK(std::strlen(usp_theme_text::label(lang, static_cast<usp_theme_text::Label>(key))) > 0);
  CHECK(std::strcmp(usp_theme_text::theme_name(1, 1), "Стекло") == 0);
}

static void test_walker() {
  lv_obj_t page, card, label, alert;
  page.children = {&card};
  card.children = {&label, &alert};
  set_num(&card, LV_STYLE_BG_COLOR, 0x0C1828);
  card.shown_bg_opa = 255;
  set_num(&card, LV_STYLE_RADIUS, 12);
  set_num(&card, LV_STYLE_BORDER_COLOR, 0x263D57);
  set_num(&label, LV_STYLE_TEXT_COLOR, 0x90A4B8);
  set_num(&label, LV_STYLE_BG_COLOR, 0x0C1828);  // colour set, but label is transparent
  label.shown_bg_opa = 0;
  set_num(&alert, LV_STYLE_BG_COLOR, 0xDC2626);
  alert.shown_bg_opa = 255;

  CHECK(usp_theme_apply::tree(&page, Theme::CLASSIC) == 0);
  CHECK(card.get(LV_STYLE_BG_COLOR) == 0x0C1828);
  CHECK(usp_theme_apply::tree(&page, Theme::GLASS) == 4);
  CHECK(card.get(LV_STYLE_BG_COLOR) == 0x22305A);
  CHECK(card.get(LV_STYLE_BG_OPA) < 255);
  CHECK(card.get(LV_STYLE_RADIUS) == 20);
  CHECK(card.get(LV_STYLE_BORDER_COLOR) == 0x434E6C);
  CHECK(!card.has(LV_STYLE_BORDER_OPA));  // outline opacity untouched
  CHECK(label.get(LV_STYLE_TEXT_COLOR) == 0xB9C6E0);
  CHECK(!label.has(LV_STYLE_BG_OPA));            // stays transparent
  CHECK(alert.get(LV_STYLE_BG_COLOR) == 0xDC2626);  // meaning kept
  // Shared code paints the Classic card colour again later: recolor()
  // brings the theme back and can run any number of times.
  set_num(&card, LV_STYLE_BG_COLOR, 0x0C1828);
  usp_theme_apply::recolor(&card, Theme::GLASS);
  usp_theme_apply::recolor(&card, Theme::GLASS);
  CHECK(card.get(LV_STYLE_BG_COLOR) == 0x22305A);
  CHECK(card.get(LV_STYLE_BORDER_COLOR) == 0x434E6C);
  CHECK(card.get(LV_STYLE_RADIUS) == 20);  // corners changed only once
  usp_theme_apply::screen(&page, Theme::GLASS);
  CHECK(page.get(LV_STYLE_BG_COLOR) == 0x0B1530);
  CHECK(page.get(LV_STYLE_BG_OPA) == 255U);
  usp_theme_apply::screen(lv_layer_top(), Theme::GLASS);
  CHECK(!lv_layer_top()->has(LV_STYLE_BG_COLOR));  // top layer stays clear
}

static void test_flatten() {
  // One exact opaque colour for the surface under a map picture.
  lv_obj_t card;
  usp_theme_apply::flatten(&card, Theme::CLASSIC, usp_theme::kCardFill);
  CHECK(!card.has(LV_STYLE_BG_COLOR));  // Classic keeps the YAML look
  usp_theme_apply::flatten(&card, Theme::GLASS, usp_theme::kCardFill);
  CHECK(card.get(LV_STYLE_BG_COLOR) == usp_theme::kCardFill);
  CHECK(card.get(LV_STYLE_BG_OPA) == 255U);
}

static void test_paint() {
  usp_theme::active() = Theme::TILES;
  CHECK(usp_theme_paint::fill(0x2563EB).hex == 0x3B82F6);
  CHECK(usp_theme_paint::text(0xF8FAFC).hex == 0xF8FAFC);
  CHECK(usp_theme_paint::text_rgb(0x91A8B2) == 0x9AA4B2);
  CHECK(usp_theme_paint::text_rgb(0x4ADE80) == 0x4ADE80);  // status green kept
  usp_theme::active() = Theme::CLASSIC;
  CHECK(usp_theme_paint::fill(0x2563EB).hex == 0x2563EB);
}

static void test_nav() {
  usp_theme::active() = Theme::GLASS;
  lv_obj_t bar, idle, active, label;
  active.children = {&label};
  usp_nav_style::capsule(&bar);
  CHECK(bar.get(LV_STYLE_BG_COLOR) == 0x22305A);  // same tint as the cards
  CHECK(bar.get(LV_STYLE_BG_OPA) < 255U);
  CHECK(bar.get(LV_STYLE_RADIUS) == static_cast<uint32_t>(LV_RADIUS_CIRCLE));
  CHECK(bar.get(LV_STYLE_BORDER_POST) == 1U);
  usp_nav_style::apply(&idle, false);
  usp_nav_style::apply(&active, true);
  CHECK(idle.get(LV_STYLE_BG_OPA) == 0U);  // clear until pressed
  CHECK(idle.get(LV_STYLE_BG_OPA, LV_STATE_PRESSED) == usp_nav_style::kPillOpa);
  CHECK(active.get(LV_STYLE_BG_OPA) == usp_nav_style::kPillOpa);
  CHECK(active.get(LV_STYLE_BORDER_WIDTH) == 0U);  // no marker line
  CHECK(label.get(LV_STYLE_TEXT_COLOR) == 0xF8FAFC);
  // The other themes keep the blue marker line under the active button.
  usp_theme::active() = Theme::TILES;
  usp_nav_style::apply(&active, true);
  CHECK(active.get(LV_STYLE_BORDER_WIDTH) == 4U);
  usp_theme::active() = Theme::CLASSIC;
}

int main() {
  test_rules();
  test_texts();
  test_walker();
  test_flatten();
  test_paint();
  test_nav();
  if (failures != 0) return 1;
  std::printf("THEME_NATIVE=PASS rules texts walker flatten paint nav\n");
  return 0;
}
