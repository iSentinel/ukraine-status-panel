#pragma once
#include <cstdint>
struct lv_obj_t {
  int x{0};
  int width{0};
  uint32_t color{0};
  bool hidden{true};
};
using lv_color_t = uint32_t;
constexpr int LV_PART_MAIN = 0;
inline int lv_obj_get_style_x(lv_obj_t *obj, int) { return obj->x; }
inline int lv_obj_get_style_width(lv_obj_t *obj, int) { return obj->width; }
inline uint32_t lv_obj_get_style_bg_color(lv_obj_t *obj, int) { return obj->color; }
inline bool lv_color_eq(lv_color_t first, lv_color_t second) { return first == second; }
inline lv_color_t lv_color_hex(uint32_t value) { return value; }
inline void lv_obj_set_x(lv_obj_t *obj, int value) { obj->x = value; }
inline void lv_obj_set_width(lv_obj_t *obj, int value) { obj->width = value; }
inline void lv_obj_set_style_bg_color(lv_obj_t *obj, lv_color_t color, int) {
  obj->color = color;
}
namespace usp_lcd_navigation {
inline void hidden(lv_obj_t *obj, bool value) { obj->hidden = value; }
}  // namespace usp_lcd_navigation
