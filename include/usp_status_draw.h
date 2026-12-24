#pragma once
// Draws the map legend and the "actual" power bar inside one LVGL object
// each. One object with its own drawing code costs far less memory than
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

/** Joins equal neighbouring steps, so a normal day is only a few shapes. */
inline void draw_fact(lv_event_t *event) {
  auto *object = static_cast<lv_obj_t *>(lv_event_get_target(event));
  auto *layer = lv_event_get_layer(event);
  lv_area_t box;
  lv_obj_get_coords(object, &box);
  const int width = lv_area_get_width(&box);
  const auto &history = usp_power_fact::recorder();
  int from = 0;
  while (from < usp_power_fact::SLOTS) {
    const auto state = history.at(from);
    int to = from + 1;
    while (to < usp_power_fact::SLOTS && history.at(to) == state) ++to;
    if (state != usp_power_fact::State::UNKNOWN) {
      const int left = width * from / usp_power_fact::SLOTS;
      const int right = width * to / usp_power_fact::SLOTS;
      const bool on = state == usp_power_fact::State::ON;
      fill_rect(layer, box.x1 + left, box.y1, right - left,
                lv_area_get_height(&box),
                on ? usp_theme_paint::fill(0x1F8A4C) : lv_color_hex(0xDC3545), 0);
    }
    from = to;
  }
}

}  // namespace usp_status_draw
