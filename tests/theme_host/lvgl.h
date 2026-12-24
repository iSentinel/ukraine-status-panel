#pragma once
// Tiny LVGL stand-in for tests/theme-native.py: only what the theme code uses.
#include <cstdint>
#include <map>
#include <utility>
#include <vector>

using lv_style_selector_t = uint32_t;
using lv_style_prop_t = uint32_t;
struct lv_color_t { uint32_t hex; };
inline lv_color_t lv_color_hex(uint32_t hex) { return {hex}; }
inline lv_color_t lv_color_white() { return {0xFFFFFF}; }
inline uint32_t lv_color_to_u32(lv_color_t c) { return 0xFF000000U | c.hex; }
union lv_style_value_t { int32_t num; lv_color_t color; };

enum : uint32_t { LV_PART_MAIN = 0, LV_PART_INDICATOR = 0x020000, LV_PART_KNOB = 0x030000,
                  LV_PART_SELECTED = 0x040000, LV_PART_ITEMS = 0x050000 };
enum : uint32_t { LV_STATE_DEFAULT = 0, LV_STATE_CHECKED = 1, LV_STATE_PRESSED = 0x20 };
enum : uint32_t { LV_STYLE_PROP_INV = 0, LV_STYLE_BG_COLOR, LV_STYLE_BG_OPA,
                  LV_STYLE_BORDER_COLOR, LV_STYLE_BORDER_OPA, LV_STYLE_TEXT_COLOR,
                  LV_STYLE_RADIUS, LV_STYLE_BORDER_WIDTH, LV_STYLE_BORDER_SIDE,
                  LV_STYLE_BORDER_POST };
enum : int32_t { LV_RADIUS_CIRCLE = 0x7FFF };
enum : uint32_t { LV_BORDER_SIDE_BOTTOM = 1 };
enum : uint8_t { LV_OPA_TRANSP = 0, LV_OPA_COVER = 255 };

struct lv_obj_t {
  std::map<std::pair<uint32_t, uint32_t>, lv_style_value_t> local;
  std::vector<lv_obj_t *> children;
  uint8_t shown_bg_opa{0};      // What the LVGL theme would give.
  uint8_t shown_border_opa{255};
  uint32_t get(uint32_t prop, uint32_t sel = 0) const { return local.at({prop, sel}).num; }
  bool has(uint32_t prop, uint32_t sel = 0) const { return local.count({prop, sel}) != 0; }
};

inline lv_obj_t *lv_layer_top() { static lv_obj_t top; return &top; }
inline int lv_obj_get_local_style_prop(lv_obj_t *o, uint32_t p, lv_style_value_t *v, uint32_t s) {
  auto it = o->local.find({p, s});
  if (it == o->local.end()) return 0;
  *v = it->second;
  return 1;
}
inline void lv_obj_set_local_style_prop(lv_obj_t *o, uint32_t p, lv_style_value_t v, uint32_t s) {
  o->local[{p, s}] = v;
}
inline uint8_t lv_obj_get_style_bg_opa(lv_obj_t *o, uint32_t) { return o->shown_bg_opa; }
inline uint8_t lv_obj_get_style_border_opa(lv_obj_t *o, uint32_t) { return o->shown_border_opa; }
inline uint32_t lv_obj_get_child_count(const lv_obj_t *o) { return o->children.size(); }
inline lv_obj_t *lv_obj_get_child(lv_obj_t *o, int32_t i) {
  return i < static_cast<int32_t>(o->children.size()) ? o->children[i] : nullptr;
}
inline void set_num(lv_obj_t *o, uint32_t p, int32_t n) { lv_style_value_t v; v.num = n; o->local[{p, 0}] = v; }
// Style setters keep the part/state selector, like LVGL does.
inline void set_sel(lv_obj_t *o, uint32_t p, uint32_t s, int32_t n) { lv_style_value_t v; v.num = n; o->local[{p, s}] = v; }
inline void lv_obj_set_style_bg_color(lv_obj_t *o, lv_color_t c, uint32_t s) { set_sel(o, LV_STYLE_BG_COLOR, s, c.hex); }
inline void lv_obj_set_style_bg_opa(lv_obj_t *o, uint8_t v, uint32_t s) { set_sel(o, LV_STYLE_BG_OPA, s, v); }
inline void lv_obj_set_style_text_color(lv_obj_t *o, lv_color_t c, uint32_t s) { set_sel(o, LV_STYLE_TEXT_COLOR, s, c.hex); }
inline void lv_obj_set_style_radius(lv_obj_t *o, int32_t v, uint32_t s) { set_sel(o, LV_STYLE_RADIUS, s, v); }
inline void lv_obj_set_style_border_width(lv_obj_t *o, int32_t v, uint32_t s) { set_sel(o, LV_STYLE_BORDER_WIDTH, s, v); }
inline void lv_obj_set_style_border_color(lv_obj_t *o, lv_color_t c, uint32_t s) { set_sel(o, LV_STYLE_BORDER_COLOR, s, c.hex); }
inline void lv_obj_set_style_border_opa(lv_obj_t *o, uint8_t v, uint32_t s) { set_sel(o, LV_STYLE_BORDER_OPA, s, v); }
inline void lv_obj_set_style_border_side(lv_obj_t *o, uint32_t v, uint32_t s) { set_sel(o, LV_STYLE_BORDER_SIDE, s, v); }
inline void lv_obj_set_style_border_post(lv_obj_t *o, bool v, uint32_t s) { set_sel(o, LV_STYLE_BORDER_POST, s, v); }
