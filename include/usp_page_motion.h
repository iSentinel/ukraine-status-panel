#pragma once
// Page turn effects for swipe navigation.
//
// Two small parts live here:
//
// 1. Motion - an optional "slide" effect when a swipe changes the page.
//    It is OFF by default (setting value 0). Earlier hardware tests showed
//    that full-screen movement can flicker on this panel, so the effect is
//    a user choice, it is short (kSlideMs, never above 160 ms) and it is
//    used only for swipes. Buttons and automatic page changes stay instant.
//
// 2. Dots - a row of small dots at the bottom edge. After each swipe the
//    current page dot lights up and the row fades out after a moment.
//    The row is tiny, so redrawing it is cheap. It is always safe to use.

#include "usp_swipe_navigation.h"

#include <lvgl.h>

namespace usp_page_motion {

/** Stored values of the "page turn" setting. */
enum class Effect : uint8_t { NONE = 0, SLIDE = 1 };

constexpr uint32_t kSlideMs = 150;     // Short enough for the 160 ms limit.
constexpr uint32_t kDotsShowMs = 900;  // Time before the dots fade out.
constexpr uint32_t kDotsFadeMs = 250;
constexpr int32_t kDotSize = 8;
constexpr int32_t kDotGap = 10;
constexpr uint32_t kDotIdle = 0x34424E;
constexpr uint32_t kDotActive = 0xF8FAFC;

/** Turn a stored number into a known effect (unknown values mean NONE). */
constexpr Effect sanitize(uint8_t value) {
  return value == 1 ? Effect::SLIDE : Effect::NONE;
}

/** Pick the LVGL screen animation for one swipe direction. */
constexpr lv_screen_load_anim_t animation_for(Effect effect,
                                              usp_lcd_gesture::Action action) {
  if (effect != Effect::SLIDE) return LV_SCREEN_LOAD_ANIM_NONE;
  if (action == usp_lcd_gesture::Action::NEXT)
    return LV_SCREEN_LOAD_ANIM_MOVE_LEFT;  // New page comes from the right.
  if (action == usp_lcd_gesture::Action::PREVIOUS)
    return LV_SCREEN_LOAD_ANIM_MOVE_RIGHT;
  return LV_SCREEN_LOAD_ANIM_NONE;
}

/** Remembers the swipe direction only while one page change runs. */
class Motion {
 public:
  /** Call right before the swipe starts the page change. */
  void request(usp_lcd_gesture::Action action) { this->action_ = action; }

  /** Call right after the page change, so later changes stay instant. */
  void clear() { this->action_ = usp_lcd_gesture::Action::NONE; }

  /**
   * Show a page with the effect chosen in settings.
   *
   * lvgl   - the LVGL component (id(panel_lvgl)).
   * page   - the page to show (id(page_...)).
   * stored - the stored setting value (id(page_turn_effect)).
   */
  template<typename Lvgl, typename Page>
  void show(Lvgl *lvgl, Page *page, uint8_t stored) const {
    const auto anim = animation_for(sanitize(stored), this->action_);
    lvgl->show_page(page->index, anim,
                    anim == LV_SCREEN_LOAD_ANIM_NONE ? 0 : kSlideMs);
  }

 private:
  usp_lcd_gesture::Action action_{usp_lcd_gesture::Action::NONE};
};

inline Motion &motion() {
  static Motion instance;
  return instance;
}

// Pages reached by swiping, in swipe order. History (4) is in MAIN_PAGES,
// but the swipe handler in the YAML skips it, so it gets no dot.
constexpr uint8_t kDotPages[] = {0, 1, 2, 3, 12, 9};
constexpr int32_t kDotCount = sizeof(kDotPages) / sizeof(kDotPages[0]);

/** Position of a page in the swipe circle, or -1 for other pages. */
constexpr int index_of(uint8_t page) {
  for (int32_t i = 0; i < kDotCount; ++i) {
    if (kDotPages[i] == page) return static_cast<int>(i);
  }
  return -1;
}

/** The row of page dots shown after a swipe. */
class Dots {
 public:
  /** Build the dots once on the top layer. Touches pass through them. */
  void attach(lv_obj_t *layer) {
    const int32_t count = kDotCount;
    const int32_t width = count * kDotSize + (count - 1) * kDotGap;
    this->row_ = plain_(layer, width, kDotSize, 0);
    lv_obj_align(this->row_, LV_ALIGN_BOTTOM_MID, 0, -14);
    for (int32_t i = 0; i < count; ++i) {
      auto *dot = plain_(this->row_, kDotSize, kDotSize, kDotIdle);
      lv_obj_set_pos(dot, i * (kDotSize + kDotGap), 0);
      lv_obj_set_style_radius(dot, LV_RADIUS_CIRCLE, LV_PART_MAIN);
      lv_obj_set_style_bg_opa(dot, LV_OPA_COVER, LV_PART_MAIN);
    }
    lv_obj_add_flag(this->row_, LV_OBJ_FLAG_HIDDEN);
  }

  /** Light up the dot of this page, then fade the row out. */
  void show(uint8_t page) {
    const int index = index_of(page);
    if (this->row_ == nullptr || index < 0) return;
    const uint32_t count = lv_obj_get_child_count(this->row_);
    for (uint32_t i = 0; i < count; ++i) {
      const bool active = static_cast<int>(i) == index;
      lv_obj_set_style_bg_color(lv_obj_get_child(this->row_, i),
          lv_color_hex(active ? kDotActive : kDotIdle), LV_PART_MAIN);
    }
    lv_anim_delete(this->row_, nullptr);
    lv_obj_set_style_opa(this->row_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_remove_flag(this->row_, LV_OBJ_FLAG_HIDDEN);
    this->fade_out_();
  }

 private:
  /** A plain box without border, padding, scrolling or clicks. */
  static lv_obj_t *plain_(lv_obj_t *parent, int32_t w, int32_t h,
                          uint32_t color) {
    auto *box = lv_obj_create(parent);
    lv_obj_remove_style_all(box);
    lv_obj_set_size(box, w, h);
    lv_obj_set_style_bg_color(box, lv_color_hex(color), LV_PART_MAIN);
    lv_obj_remove_flag(box, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(box, LV_OBJ_FLAG_SCROLLABLE);
    return box;
  }

  void fade_out_() {
    lv_anim_t anim;
    lv_anim_init(&anim);
    lv_anim_set_var(&anim, this->row_);
    lv_anim_set_values(&anim, LV_OPA_COVER, LV_OPA_TRANSP);
    lv_anim_set_delay(&anim, kDotsShowMs);
    lv_anim_set_duration(&anim, kDotsFadeMs);
    lv_anim_set_exec_cb(&anim, [](void *row, int32_t opa) {
      lv_obj_set_style_opa(static_cast<lv_obj_t *>(row),
                           static_cast<lv_opa_t>(opa), LV_PART_MAIN);
    });
    lv_anim_set_completed_cb(&anim, [](lv_anim_t *done) {
      lv_obj_add_flag(static_cast<lv_obj_t *>(lv_anim_get_user_data(done)),
                      LV_OBJ_FLAG_HIDDEN);
    });
    lv_anim_set_user_data(&anim, this->row_);
    lv_anim_start(&anim);
  }

  lv_obj_t *row_{};
};

inline Dots &dots() {
  static Dots instance;
  return instance;
}

}  // namespace usp_page_motion
