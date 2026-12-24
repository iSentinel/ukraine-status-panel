#include "lvgl.h"
#include "usp_swipe_navigation.h"
#include "usp_transition_policy.h"

#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <initializer_list>

namespace {

using usp_lcd_gesture::Action;
using usp_transition_policy::Decision;
using usp_transition_policy::Evidence;
using usp_transition_policy::Preference;
using usp_transition_policy::Settings;

constexpr uint8_t WEATHER = 2;
constexpr uint8_t POWER = 3;
constexpr int WIDTH = 160;
constexpr int HEIGHT = 96;
constexpr Settings SHORT{Preference::SHORT, false};
// These values authorize only the simulated host test.
constexpr Evidence SIMULATED_EVIDENCE{true, true, true, true, true, 100};

enum class Result { Same, Direct, Animating, Busy, Menu };

class TestPanel {
 public:
  explicit TestPanel(lv_display_t *display) : display_(display) {
    for (uint8_t id : usp_lcd_gesture::MAIN_PAGES) {
      screens_[id] = lv_obj_create(nullptr);
      lv_obj_add_event_cb(screens_[id], loaded, LV_EVENT_SCREEN_LOADED, this);
    }
    move_to(0);
  }

  Result navigate(Action action, const Settings &settings,
                  const Evidence &evidence) {
    if (action == Action::MENU) return Result::Menu;
    if (busy_) return Result::Busy;
    const uint8_t destination = usp_lcd_gesture::adjacent_page(page_, action);
    if (destination == page_) return Result::Same;
    const Decision decision = usp_transition_policy::choose(settings, evidence);
    const bool can_slide = (page_ == WEATHER && destination == POWER)
        || (page_ == POWER && destination == WEATHER);
    page_ = destination;
    screen_ = screens_[destination];
    if (!decision.animate || !can_slide) {
      lv_screen_load(screen_);
      return Result::Direct;
    }
    busy_ = true;
    const auto direction = action == Action::NEXT
        ? LV_SCREEN_LOAD_ANIM_MOVE_LEFT : LV_SCREEN_LOAD_ANIM_MOVE_RIGHT;
    lv_screen_load_anim(screen_, direction, decision.duration_ms, 0, false);
    return Result::Animating;
  }

  void move_to(uint8_t id) {
    assert(!busy_ && screens_[id] != nullptr);
    page_ = id;
    screen_ = screens_[id];
    lv_screen_load(screen_);
  }

  bool busy() const { return busy_; }
  uint8_t page() const { return page_; }
  lv_obj_t *target() const { return screen_; }
  lv_obj_t *visible() const { return lv_display_get_screen_active(display_); }

 private:
  static void loaded(lv_event_t *event) {
    auto *self = static_cast<TestPanel *>(lv_event_get_user_data(event));
    if (lv_event_get_target(event) == self->screen_) self->busy_ = false;
  }

  lv_display_t *display_;
  std::array<lv_obj_t *, 13> screens_{};
  lv_obj_t *screen_ = nullptr;
  uint8_t page_ = 0;
  bool busy_ = false;
};

void advance(unsigned milliseconds) {
  for (unsigned time = 0; time < milliseconds; time += 5) {
    lv_tick_inc(5);
    lv_timer_handler();
  }
}

Action gesture(bool left) {
  usp_lcd_gesture::Gesture finger;
  finger.press(left ? 122 : 28, 60, 1000, true, false, false);
  return finger.release(left ? 28 : 122, 60, 1080);
}

void test_slides(TestPanel &panel) {
  panel.move_to(WEATHER);
  advance(25);
  assert(panel.navigate(gesture(true), SHORT, SIMULATED_EVIDENCE)
      == Result::Animating);
  advance(35);
  assert(panel.busy());
  assert(lv_obj_get_x(panel.target()) > 0);
  assert(panel.navigate(gesture(false), SHORT, SIMULATED_EVIDENCE)
      == Result::Busy);
  assert(panel.navigate(Action::MENU, SHORT, SIMULATED_EVIDENCE)
      == Result::Menu);
  advance(150);
  assert(!panel.busy() && panel.page() == POWER);
  assert(panel.visible() == panel.target());

  assert(panel.navigate(gesture(false), SHORT, SIMULATED_EVIDENCE)
      == Result::Animating);
  advance(35);
  assert(panel.busy());
  assert(lv_obj_get_x(panel.target()) < 0);
  advance(150);
  assert(!panel.busy() && panel.page() == WEATHER);
  assert(panel.visible() == panel.target());
}

void test_direct(TestPanel &panel) {
  panel.move_to(WEATHER);
  const auto next = gesture(true);
  const Settings reduced{Preference::SHORT, true};
  for (const auto settings : {usp_transition_policy::defaults(), reduced}) {
    assert(panel.navigate(next, settings, SIMULATED_EVIDENCE)
        == Result::Direct);
    assert(!panel.busy() && panel.visible() == panel.target());
    panel.move_to(WEATHER);
  }
  assert(panel.navigate(next, SHORT, Evidence{}) == Result::Direct);
  assert(panel.page() == POWER);
  panel.move_to(usp_lcd_gesture::MAIN_PAGES[
      usp_lcd_gesture::MAIN_PAGE_COUNT - 1]);
  assert(panel.navigate(next, SHORT, SIMULATED_EVIDENCE) == Result::Direct);
  assert(panel.page() == 0);
  assert(panel.navigate(gesture(false), SHORT, SIMULATED_EVIDENCE)
      == Result::Direct);
  assert(panel.page() == usp_lcd_gesture::MAIN_PAGES[
      usp_lcd_gesture::MAIN_PAGE_COUNT - 1]);
}

}  // namespace

int main() {
  lv_init();
  auto *display = lv_display_create(WIDTH, HEIGHT);
  lv_display_set_color_format(display, LV_COLOR_FORMAT_RGB565);
  static uint16_t pixels[WIDTH * 24];
  lv_display_set_buffers(display, pixels, nullptr, sizeof(pixels),
                         LV_DISPLAY_RENDER_MODE_PARTIAL);
  lv_display_set_flush_cb(
      display, [](lv_display_t *display, const lv_area_t *, uint8_t *) {
        lv_display_flush_ready(display);
      });
  TestPanel panel(display);
  test_slides(panel);
  test_direct(panel);
  lv_deinit();
  std::puts("R43316_LVGL_HOST_SLIDES=PASS both_directions=2 "
            "repeated_swipe=blocked menu=available reduced_motion=direct "
            "wrap=2 physical_lcd=not_tested");
}
