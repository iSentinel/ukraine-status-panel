#pragma once
// Small host stand-in for the LVGL calls used by usp_quick_shade.h and
// usp_page_motion.h. It records state so the test can check it. Animations
// do not run by themselves: the test calls finish_animations().
#include <algorithm>
#include <cstdint>
#include <utility>
#include <vector>

struct lv_point_t { int32_t x; int32_t y; };
struct lv_color_t { uint32_t hex; };
inline lv_color_t lv_color_hex(uint32_t hex) { return {hex}; }
using lv_opa_t = uint8_t;
constexpr lv_opa_t LV_OPA_TRANSP = 0;
constexpr lv_opa_t LV_OPA_COVER = 255;
using lv_style_selector_t = uint32_t;
constexpr lv_style_selector_t LV_PART_MAIN = 0;
constexpr int32_t LV_RADIUS_CIRCLE = 0x7FFF;
enum lv_obj_flag_t : uint32_t {
  LV_OBJ_FLAG_HIDDEN = 1, LV_OBJ_FLAG_CLICKABLE = 2, LV_OBJ_FLAG_SCROLLABLE = 4
};
enum lv_event_code_t {
  LV_EVENT_ALL, LV_EVENT_PRESSED, LV_EVENT_PRESSING, LV_EVENT_RELEASED,
  LV_EVENT_PRESS_LOST
};
enum lv_align_t { LV_ALIGN_BOTTOM_MID };
enum lv_screen_load_anim_t {
  LV_SCREEN_LOAD_ANIM_NONE, LV_SCREEN_LOAD_ANIM_MOVE_LEFT,
  LV_SCREEN_LOAD_ANIM_MOVE_RIGHT
};

struct lv_event_t;
using lv_event_cb_t = void (*)(lv_event_t *);
struct lv_event_t { lv_event_code_t code; void *user; };

struct lv_obj_t {
  uint32_t flags = LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE;
  int32_t x = 0, y = 0, w = 0, h = 0, radius = 0;
  uint32_t bg = 0;
  lv_opa_t bg_opa = 0, opa = LV_OPA_COVER;
  lv_obj_t *parent = nullptr;
  std::vector<lv_obj_t *> children;
  std::vector<std::pair<lv_event_cb_t, void *>> callbacks;
};

inline std::vector<lv_obj_t *> &created_objects() {
  static std::vector<lv_obj_t *> all;
  return all;
}
inline lv_obj_t *lv_obj_create(lv_obj_t *parent) {
  auto *obj = new lv_obj_t;
  obj->parent = parent;
  if (parent != nullptr) parent->children.push_back(obj);
  created_objects().push_back(obj);
  return obj;
}
inline void lv_obj_remove_style_all(lv_obj_t *) {}
inline void lv_obj_set_size(lv_obj_t *o, int32_t w, int32_t h) { o->w = w; o->h = h; }
inline void lv_obj_set_pos(lv_obj_t *o, int32_t x, int32_t y) { o->x = x; o->y = y; }
inline void lv_obj_set_y(lv_obj_t *o, int32_t y) { o->y = y; }
inline void lv_obj_align(lv_obj_t *, lv_align_t, int32_t, int32_t) {}
inline void lv_obj_add_flag(lv_obj_t *o, lv_obj_flag_t f) { o->flags |= f; }
inline void lv_obj_remove_flag(lv_obj_t *o, lv_obj_flag_t f) { o->flags &= ~f; }
inline bool lv_obj_has_flag(const lv_obj_t *o, lv_obj_flag_t f) { return (o->flags & f) != 0; }
inline void lv_obj_set_style_bg_color(lv_obj_t *o, lv_color_t c, lv_style_selector_t) { o->bg = c.hex; }
inline void lv_obj_set_style_bg_opa(lv_obj_t *o, lv_opa_t v, lv_style_selector_t) { o->bg_opa = v; }
inline void lv_obj_set_style_opa(lv_obj_t *o, lv_opa_t v, lv_style_selector_t) { o->opa = v; }
inline void lv_obj_set_style_radius(lv_obj_t *o, int32_t r, lv_style_selector_t) { o->radius = r; }
inline uint32_t lv_obj_get_child_count(const lv_obj_t *o) { return o->children.size(); }
inline lv_obj_t *lv_obj_get_child(const lv_obj_t *o, int32_t i) { return o->children.at(i); }
inline void lv_obj_add_event_cb(lv_obj_t *o, lv_event_cb_t cb, lv_event_code_t, void *user) {
  o->callbacks.emplace_back(cb, user);
}
inline lv_event_code_t lv_event_get_code(lv_event_t *e) { return e->code; }
inline void *lv_event_get_user_data(lv_event_t *e) { return e->user; }

/** Deliver one pointer event to an object, like LVGL does. */
inline void fire(lv_obj_t *obj, lv_event_code_t code) {
  for (auto &cb : obj->callbacks) {
    lv_event_t event{code, cb.second};
    cb.first(&event);
  }
}

struct lv_indev_t { lv_point_t point{0, 0}; };
inline lv_indev_t &test_input() { static lv_indev_t input; return input; }
inline lv_indev_t *lv_indev_active() { return &test_input(); }
inline void lv_indev_get_point(const lv_indev_t *i, lv_point_t *p) { *p = i->point; }

struct lv_anim_t;
using lv_anim_exec_xcb_t = void (*)(void *, int32_t);
using lv_anim_completed_cb_t = void (*)(lv_anim_t *);
using lv_anim_path_cb_t = int32_t (*)(const lv_anim_t *);
struct lv_anim_t {
  void *var = nullptr, *user = nullptr;
  int32_t start = 0, end = 0;
  uint32_t delay = 0, duration = 0;
  lv_anim_exec_xcb_t exec = nullptr;
  lv_anim_completed_cb_t done = nullptr;
};
inline int32_t lv_anim_path_ease_out(const lv_anim_t *) { return 0; }
inline std::vector<lv_anim_t> &animations() {
  static std::vector<lv_anim_t> list;
  return list;
}
inline void lv_anim_init(lv_anim_t *a) { *a = lv_anim_t{}; }
inline void lv_anim_set_var(lv_anim_t *a, void *v) { a->var = v; }
inline void lv_anim_set_user_data(lv_anim_t *a, void *u) { a->user = u; }
inline void *lv_anim_get_user_data(const lv_anim_t *a) { return a->user; }
inline void lv_anim_set_values(lv_anim_t *a, int32_t s, int32_t e) { a->start = s; a->end = e; }
inline void lv_anim_set_duration(lv_anim_t *a, uint32_t d) { a->duration = d; }
inline void lv_anim_set_delay(lv_anim_t *a, uint32_t d) { a->delay = d; }
inline void lv_anim_set_path_cb(lv_anim_t *, lv_anim_path_cb_t) {}
inline void lv_anim_set_exec_cb(lv_anim_t *a, lv_anim_exec_xcb_t cb) { a->exec = cb; }
inline void lv_anim_set_completed_cb(lv_anim_t *a, lv_anim_completed_cb_t cb) { a->done = cb; }
inline bool lv_anim_delete(void *var, lv_anim_exec_xcb_t) {
  auto &list = animations();
  const auto before = list.size();
  list.erase(std::remove_if(list.begin(), list.end(),
                            [var](const lv_anim_t &a) { return a.var == var; }),
             list.end());
  return list.size() != before;
}
inline void lv_anim_start(const lv_anim_t *a) {
  lv_anim_delete(a->var, nullptr);
  animations().push_back(*a);
}

/** Jump every running animation to its end and report completion. */
inline void finish_animations() {
  while (!animations().empty()) {
    lv_anim_t a = animations().front();
    animations().erase(animations().begin());
    if (a.exec != nullptr) a.exec(a.var, a.end);
    if (a.done != nullptr) a.done(&a);
  }
}

inline lv_obj_t *lv_layer_top() {
  static lv_obj_t layer;
  return &layer;
}
