#pragma once

#include <algorithm>
#include <cstddef>
#include "usp_lcd_navigation_controller.h"

namespace usp_outage_segments {

inline void update(lv_obj_t *segment, int x, int width, lv_color_t color) {
  if (lv_obj_get_style_x(segment, LV_PART_MAIN) != x) lv_obj_set_x(segment, x);
  if (lv_obj_get_style_width(segment, LV_PART_MAIN) != width)
    lv_obj_set_width(segment, width);
  if (!lv_color_eq(lv_obj_get_style_bg_color(segment, LV_PART_MAIN), color))
    lv_obj_set_style_bg_color(segment, color, LV_PART_MAIN);
  usp_lcd_navigation::hidden(segment, false);
}

// Keep every unchanged segment visible without invalidating it again.
template<class Frame, size_t Capacity>
void render_frame(const Frame &frame, lv_obj_t *const (&segments)[Capacity],
                  int origin_x, int scale_width, bool schedule_valid) {
  constexpr int DAY_MINUTES = 1440;
  const size_t count = schedule_valid && frame.valid
                           ? std::min(frame.count, Capacity) : 0;
  for (size_t index = 0; index < Capacity; ++index) {
    const uint8_t type = index < count ? frame.slots[index].type : 0;
    if (type != 2 && type != 3) {
      usp_lcd_navigation::hidden(segments[index], true);
      continue;
    }
    const int start = frame.slots[index].start_min;
    const int end = frame.slots[index].end_min;
    const int x = origin_x + scale_width * start / DAY_MINUTES;
    const int scaled_width = scale_width * (end - start) / DAY_MINUTES;
    update(segments[index], x, scaled_width < 3 ? 3 : scaled_width,
           lv_color_hex(type == 2 ? 0xDC3545 : 0xFACC15));
  }
}

template<class Client, size_t Capacity>
void render(Client &client, lv_obj_t *const (&segments)[Capacity],
            int origin_x, int scale_width, bool schedule_valid) {
  render_frame(client.today_slot_frame(), segments, origin_x, scale_width,
               schedule_valid);
}

/** Change the base color only when the schedule confidence changes. */
inline void set_background(lv_obj_t *object, uint32_t rgb) {
  const auto color = lv_color_hex(rgb);
  if (!lv_color_eq(lv_obj_get_style_bg_color(object, LV_PART_MAIN), color))
    lv_obj_set_style_bg_color(object, color, LV_PART_MAIN);
}

}  // namespace usp_outage_segments
