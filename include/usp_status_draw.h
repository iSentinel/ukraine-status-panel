#pragma once
// Draws the map legend, the "actual" power bar and the outage statistics
// inside one LVGL object each. One object with its own drawing code costs far less memory than
// dozens of small labels and rectangles.

#include "lvgl.h"

#include "usp_map_legend.h"
#include "usp_power_fact.h"
#include "usp_theme_paint.h"

namespace usp_status_draw {

constexpr int LEGEND_ROW = 21;  // Height of one legend line in pixels.

struct Settings {
  const lv_font_t *font{nullptr};
  uint8_t language{0};
  uint8_t palette{0};
  int minute{0};  // Minute of the day, the end of today's statistics.
};

inline Settings &settings() {
  static Settings instance;
  return instance;
}

inline void fill_rect(lv_layer_t *layer, int x, int y, int width, int height,
                      lv_color_t color, int radius) {
  lv_draw_rect_dsc_t brush;
  lv_draw_rect_dsc_init(&brush);
  brush.bg_color = color;
  brush.bg_opa = LV_OPA_COVER;
  brush.radius = radius;
  const lv_area_t area{x, y, x + width - 1, y + height - 1};
  lv_draw_rect(layer, &brush, &area);
}

inline void draw_legend(lv_event_t *event) {
  auto *object = static_cast<lv_obj_t *>(lv_event_get_target(event));
  auto *layer = lv_event_get_layer(event);
  const Settings &now = settings();
  if (now.font == nullptr) return;
  lv_area_t box;
  lv_obj_get_coords(object, &box);
  lv_draw_label_dsc_t pen;
  lv_draw_label_dsc_init(&pen);
  pen.font = now.font;
  pen.color = usp_theme_paint::text(0xCBD5E1);
  for (size_t row = 0; row < usp_map_legend::COUNT; ++row) {
    const auto &entry = usp_map_legend::ENTRIES[row];
    const int top = box.y1 + static_cast<int>(row) * LEGEND_ROW;
    fill_rect(layer, box.x1, top + 5, 12, 12,
              lv_color_hex(usp_alert_region_colors::color_hex(
                  entry.state, now.palette)), 2);
    pen.text = entry.text[now.language < 3 ? now.language : 0];
    const lv_area_t line{box.x1 + 19, top - 1, box.x2, top + LEGEND_ROW + 3};
    lv_draw_label(layer, &pen, &line);
  }
}

/**
 * One bar of 24 hours. color_of(step) gives 0 where nothing is drawn. Equal
 * neighbouring steps are joined, so a normal day is only a few shapes.
 */
template <typename ColorOf>
inline void draw_day(lv_layer_t *layer, int x, int y, int width, int height, ColorOf color_of) {
  int from = 0;
  while (from < usp_power_fact::SLOTS) {
    const uint32_t color = color_of(from);
    int to = from + 1;
    while (to < usp_power_fact::SLOTS && color_of(to) == color) ++to;
    const int left = width * from / usp_power_fact::SLOTS;
    const int right = width * to / usp_power_fact::SLOTS;
    if (color != 0) fill_rect(layer, x + left, y, right - left, height, usp_theme_paint::fill(color), 0);
    from = to;
  }
}

inline uint32_t fact_color(usp_power_fact::State state) {
  using usp_power_fact::State;
  return state == State::ON ? 0x1F8A4C : state == State::OFF ? 0xDC3545
         : state == State::LIKELY_OFF ? 0xFACC15 : 0;
}

inline uint32_t plan_color(usp_power_fact::Plan plan) {
  using usp_power_fact::Plan;
  return plan == Plan::ON ? 0x23543B : plan == Plan::OFF ? 0xDC2626
         : plan == Plan::POSSIBLE ? 0xFACC15 : 0;
}

inline void draw_fact(lv_event_t *event) {
  auto *object = static_cast<lv_obj_t *>(lv_event_get_target(event));
  lv_area_t box;
  lv_obj_get_coords(object, &box);
  draw_day(lv_event_get_layer(event), box.x1, box.y1, lv_area_get_width(&box),
           lv_area_get_height(&box),
           [](int slot) { return fact_color(usp_power_fact::recorder().at(slot)); });
}

/** Statistics: a row per day, today first: date, plan over actual, sums. */
inline void draw_week(lv_event_t *event) {
  constexpr int TOP = 50, BAR_X = 78, BAR_WIDTH = 540, TEXT_X = 634;
  auto *object = static_cast<lv_obj_t *>(lv_event_get_target(event));
  auto *layer = lv_event_get_layer(event);
  const Settings &now = settings();
  const auto &log = usp_power_fact::recorder();
  if (now.font == nullptr || log.today() == 0) return;
  lv_area_t box;
  lv_obj_get_coords(object, &box);
  lv_draw_label_dsc_t pen;
  lv_draw_label_dsc_init(&pen);
  pen.font = now.font;
  pen.color = usp_theme_paint::text(0xCBD5E1);
  pen.text_local = 1;  // The texts below live only until the next row.
  for (int row = 0; row < usp_power_fact::DAYS; ++row) {
    const uint32_t day = log.today() - row;
    const int top = box.y1 + TOP + row * LEGEND_ROW, x = box.x1 + BAR_X;
    const auto write = [&](int left, const std::string &text) {
      pen.text = text.c_str();
      const lv_area_t line{box.x1 + left, top - 1, box.x2, top + LEGEND_ROW + 3};
      lv_draw_label(layer, &pen, &line);
    };
    write(20, usp_power_fact::date_text(day));
    fill_rect(layer, x, top + 3, BAR_WIDTH, 16, usp_theme_paint::fill(0x34424E), 0);
    draw_day(layer, x, top + 3, BAR_WIDTH, 5, [&](int slot) { return plan_color(log.plan_at(day, slot)); });
    draw_day(layer, x, top + 9, BAR_WIDTH, 10, [&](int slot) { return fact_color(log.at(day, slot)); });
    write(TEXT_X, usp_power_fact::day_line(
        log.totals(day, row == 0 ? now.minute : usp_power_fact::DAY_MINUTES), now.language));
  }
}

}  // namespace usp_status_draw
