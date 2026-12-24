// Host test for the quick settings shade and the page turn helpers.
// It uses the real headers from include/ with a small LVGL stand-in.
#include "usp_page_motion.h"
#include "usp_quick_shade.h"
#include "usp_quick_shade_text.h"

#include <cstdio>
#include <cstring>

namespace {

int failures = 0;

#define CHECK(condition)                                              \
  do {                                                                \
    if (!(condition)) {                                               \
      std::printf("FAIL line %d: %s\n", __LINE__, #condition);        \
      ++failures;                                                     \
    }                                                                 \
  } while (0)

using usp_quick_shade::kClosedY;
using usp_quick_shade::kOpenY;

/** The YAML widgets that the shade moves, rebuilt for every scenario. */
struct Scene {
  lv_obj_t handle{}, panel{}, scrim{};
  int refreshes = 0;
};

Scene scene;  // One scene object, so the shade never keeps stale pointers.

bool hidden(const lv_obj_t &obj) { return lv_obj_has_flag(&obj, LV_OBJ_FLAG_HIDDEN); }

/** Start each scenario from a closed shade and a free screen. */
Scene &fresh() {
  usp_quick_shade::shade().close_now();
  finish_animations();
  auto &nav = usp_lcd_navigation::controller();
  nav.set_modal_root(nullptr);
  nav.set_menu_open(false);
  scene = Scene{};
  lv_obj_add_flag(&scene.panel, LV_OBJ_FLAG_HIDDEN);
  lv_obj_add_flag(&scene.scrim, LV_OBJ_FLAG_HIDDEN);
  usp_quick_shade::shade().attach(&scene.handle, &scene.panel, &scene.scrim,
                                  []() { ++scene.refreshes; });
  return scene;
}

/** Press at one point, move to another, then release (or lose the press). */
void drag(lv_obj_t *target, lv_point_t from, lv_point_t to, bool lost = false) {
  test_input().point = from;
  fire(target, LV_EVENT_PRESSED);
  test_input().point = {(from.x + to.x) / 2, (from.y + to.y) / 2};
  fire(target, LV_EVENT_PRESSING);
  test_input().point = to;
  fire(target, LV_EVENT_PRESSING);
  fire(target, lost ? LV_EVENT_PRESS_LOST : LV_EVENT_RELEASED);
}

bool is_open(const Scene &s) {
  return usp_quick_shade::shade().is_open() && !hidden(s.panel) &&
         !hidden(s.scrim) && s.panel.y == kOpenY &&
         usp_lcd_navigation::controller().modal_root() == &s.panel;
}

bool is_closed(const Scene &s) {
  return !usp_quick_shade::shade().is_open() && hidden(s.panel) &&
         hidden(s.scrim) && s.panel.y == kClosedY &&
         usp_lcd_navigation::controller().modal_root() == nullptr;
}

void open_by_pull(Scene &s) {
  drag(&s.handle, {500, 5}, {500, 200});
  finish_animations();
}

void test_pull_opens_and_tap_does_nothing() {
  Scene &s = fresh();
  CHECK(usp_lcd_navigation::controller().reserved() == &s.handle);
  drag(&s.handle, {500, 5}, {500, 5});  // A tap.
  CHECK(is_closed(s));
  CHECK(s.refreshes == 0);
  drag(&s.handle, {500, 5}, {500, 45});  // Too short.
  finish_animations();
  CHECK(is_closed(s));
  open_by_pull(s);
  CHECK(is_open(s));
  CHECK(s.refreshes >= 1);
}

void test_panel_follows_finger() {
  Scene &s = fresh();
  test_input().point = {500, 5};
  fire(&s.handle, LV_EVENT_PRESSED);
  test_input().point = {500, 105};
  fire(&s.handle, LV_EVENT_PRESSING);
  CHECK(!hidden(s.panel));
  CHECK(s.panel.y == kClosedY + 100);
  CHECK(hidden(s.scrim));  // The backdrop waits for the full open.
  test_input().point = {500, 900};
  fire(&s.handle, LV_EVENT_PRESSING);
  CHECK(s.panel.y == kOpenY);  // Never past the open position.
  fire(&s.handle, LV_EVENT_PRESS_LOST);
  finish_animations();
  CHECK(is_closed(s));  // A lost press never opens the shade.
}

void test_diagonal_and_blocked_pulls() {
  Scene &s = fresh();
  drag(&s.handle, {500, 5}, {700, 100});  // More sideways than down.
  finish_animations();
  CHECK(is_closed(s));
  lv_obj_t other{};
  usp_lcd_navigation::controller().set_modal_root(&other);
  drag(&s.handle, {500, 5}, {500, 200});
  finish_animations();
  CHECK(!usp_quick_shade::shade().is_open());
  CHECK(hidden(s.panel));
  CHECK(usp_lcd_navigation::controller().modal_root() == &other);
  usp_lcd_navigation::controller().set_modal_root(nullptr);
  usp_lcd_navigation::controller().set_menu_open(true);
  drag(&s.handle, {500, 5}, {500, 200});
  finish_animations();
  CHECK(is_closed(s));
}

void test_closing_paths() {
  Scene &s = fresh();
  open_by_pull(s);
  drag(&s.panel, {500, 250}, {500, 220});  // Small push: stays open.
  finish_animations();
  CHECK(is_open(s));
  drag(&s.panel, {500, 250}, {500, 150});  // Push up: closes.
  finish_animations();
  CHECK(is_closed(s));
  open_by_pull(s);
  usp_quick_shade::shade().close();  // Close button or backdrop tap.
  CHECK(hidden(s.scrim));
  finish_animations();
  CHECK(is_closed(s));
  drag(&s.handle, {500, 5}, {500, 200});
  usp_quick_shade::shade().close_now();  // Page change during opening.
  CHECK(is_closed(s));
  finish_animations();
  CHECK(is_closed(s));
}

void test_texts() {
  using usp_quick_shade_text::label;
  for (unsigned lang = 0; lang < 4; ++lang) {
    for (unsigned key = 0; key < usp_quick_shade_text::kCount; ++key) {
      const char *text = label(lang, static_cast<usp_quick_shade_text::Label>(key));
      CHECK(text != nullptr && std::strlen(text) > 0);
    }
  }
  CHECK(std::strcmp(label(7, usp_quick_shade_text::Label::CLOSE), "Close") == 0);
  CHECK(std::strcmp(label(0, usp_quick_shade_text::Label::COUNT), "") == 0);
  CHECK(std::strcmp(label(1, usp_quick_shade_text::Label::NIGHT), "Ночной режим") == 0);
}

/** Records what the page turn helper asks the LVGL component to do. */
struct FakeLvgl {
  size_t index = 99;
  lv_screen_load_anim_t anim = LV_SCREEN_LOAD_ANIM_NONE;
  uint32_t time = 99;
  void show_page(size_t i, lv_screen_load_anim_t a, uint32_t t) {
    index = i;
    anim = a;
    time = t;
  }
};
struct FakePage { size_t index; };

void test_motion() {
  using usp_lcd_gesture::Action;
  using namespace usp_page_motion;
  FakeLvgl lvgl;
  FakePage page{4};
  motion().show(&lvgl, &page, 1);  // No swipe: instant even with "Slide".
  CHECK(lvgl.index == 4 && lvgl.anim == LV_SCREEN_LOAD_ANIM_NONE && lvgl.time == 0);
  motion().request(Action::NEXT);
  motion().show(&lvgl, &page, 0);  // Effect off: instant.
  CHECK(lvgl.anim == LV_SCREEN_LOAD_ANIM_NONE);
  motion().show(&lvgl, &page, 1);
  CHECK(lvgl.anim == LV_SCREEN_LOAD_ANIM_MOVE_LEFT && lvgl.time == kSlideMs);
  motion().request(Action::PREVIOUS);
  motion().show(&lvgl, &page, 1);
  CHECK(lvgl.anim == LV_SCREEN_LOAD_ANIM_MOVE_RIGHT);
  motion().show(&lvgl, &page, 200);  // Unknown stored value: instant.
  CHECK(lvgl.anim == LV_SCREEN_LOAD_ANIM_NONE);
  motion().clear();
  motion().show(&lvgl, &page, 1);
  CHECK(lvgl.anim == LV_SCREEN_LOAD_ANIM_NONE);
  CHECK(kSlideMs <= 160);
}

void test_dots() {
  using namespace usp_page_motion;
  CHECK(index_of(0) == 0 && index_of(9) == kDotCount - 1);
  CHECK(index_of(4) == -1 && index_of(5) == -1 && index_of(8) == -1);
  dots().attach(lv_layer_top());
  lv_obj_t *row = lv_layer_top()->children.back();
  CHECK(lv_obj_get_child_count(row) == static_cast<uint32_t>(kDotCount));
  CHECK(!lv_obj_has_flag(row, LV_OBJ_FLAG_CLICKABLE));
  CHECK(hidden(*row));
  dots().show(5);  // Settings is not in the circle: nothing changes.
  CHECK(hidden(*row));
  dots().show(12);
  CHECK(!hidden(*row) && row->opa == LV_OPA_COVER);
  CHECK(lv_obj_get_child(row, index_of(12))->bg == kDotActive);
  CHECK(lv_obj_get_child(row, 0)->bg == kDotIdle);
  finish_animations();
  CHECK(hidden(*row) && row->opa == LV_OPA_TRANSP);
}

}  // namespace

int main() {
  test_pull_opens_and_tap_does_nothing();
  test_panel_follows_finger();
  test_diagonal_and_blocked_pulls();
  test_closing_paths();
  test_texts();
  test_motion();
  test_dots();
  if (failures != 0) {
    std::printf("QUICK_SHADE_NATIVE=FAIL failures=%d\n", failures);
    return 1;
  }
  std::printf("QUICK_SHADE_NATIVE=PASS pull tap diagonal blocked close texts motion dots\n");
  return 0;
}
