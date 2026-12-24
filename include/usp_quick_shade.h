#pragma once
// Quick settings shade: a panel that the user pulls down from the top edge.
//
// How it works, in plain words:
//  * A small handle strip sits at the top centre of every page.
//  * Press the handle and drag down: the panel follows the finger.
//  * Let go: the panel opens fully when it was pulled at least kCommitPx,
//    otherwise it slides back up. A simple tap on the handle does nothing.
//  * When the panel is open, it closes with the close button, a tap on the
//    dark backdrop, or a drag up of at least kCloseDragPx on the panel.
//  * Only one short movement animation runs (kAnimMs). No blur and no extra
//    frame buffer are used, so the redraw cost stays small.
//  * While the panel is visible it is the "modal root" of the navigation
//    controller, so page swipes and the header menu are switched off.
//
// The widgets themselves are declared in the firmware YAML. This file only
// moves them and keeps the open/closed state.

#include "usp_lcd_navigation_controller.h"

#include <cstdlib>
#include <functional>
#include <lvgl.h>

namespace usp_quick_shade {

constexpr int32_t kPanelHeight = 420;  // Must match the YAML panel height.
constexpr int32_t kOpenY = -16;        // Hides the rounded top corners.
constexpr int32_t kClosedY = -kPanelHeight;
constexpr int32_t kCommitPx = 80;      // Pull distance that opens the shade.
constexpr int32_t kCloseDragPx = 60;   // Push-up distance that closes it.
constexpr uint32_t kAnimMs = 180;      // One short ease-out movement.

/** What the shade is doing right now. */
enum class State : uint8_t { CLOSED, PULLING, OPENING, OPEN, PUSHING, CLOSING };

/** Return true when a drag is mostly vertical (at least 2:1). */
constexpr bool mostly_vertical(int32_t dx, int32_t dy) {
  return std::abs(dy) >= 2 * std::abs(dx);
}

/** Keep a panel position between "fully hidden" and "fully open". */
constexpr int32_t clamp_y(int32_t y) {
  return y < kClosedY ? kClosedY : (y > kOpenY ? kOpenY : y);
}

class Shade {
 public:
  using Callback = std::function<void()>;

  /**
   * Connect the YAML widgets.
   *
   * handle  - the strip at the top edge that starts a pull.
   * panel   - the shade itself (starts hidden at kClosedY).
   * scrim   - the dark full-screen backdrop behind the open panel.
   * refresh - called each time the panel appears, to update its texts.
   */
  void attach(lv_obj_t *handle, lv_obj_t *panel, lv_obj_t *scrim,
              Callback refresh) {
    this->handle_ = handle;
    this->panel_ = panel;
    this->scrim_ = scrim;
    this->refresh_ = std::move(refresh);
    lv_obj_add_event_cb(handle, handle_event_, LV_EVENT_ALL, this);
    lv_obj_add_event_cb(panel, panel_event_, LV_EVENT_ALL, this);
    // The page swipe logic must not also react to a pull on the handle.
    usp_lcd_navigation::controller().reserve(handle);
    this->move_(kClosedY);
  }

  bool is_open() const { return this->state_ != State::CLOSED; }

  /** Slide the panel down to the open position. */
  void open() {
    if (this->state_ != State::CLOSED || !this->allowed_()) return;
    this->show_();
    this->animate_(kOpenY, State::OPENING);
  }

  /** Slide the panel up and hide it. */
  void close() {
    if (this->state_ == State::CLOSED || this->state_ == State::CLOSING)
      return;
    usp_lcd_navigation::hidden(this->scrim_, true);
    this->animate_(kClosedY, State::CLOSING);
  }

  /** Hide at once, without animation (page change, sleep, mode change). */
  void close_now() {
    if (this->panel_ == nullptr || this->state_ == State::CLOSED) return;
    lv_anim_delete(this, nullptr);
    this->move_(kClosedY);
    this->finish_close_();
  }

 private:
  static void handle_event_(lv_event_t *event) {
    auto *self = static_cast<Shade *>(lv_event_get_user_data(event));
    const auto code = lv_event_get_code(event);
    if (code == LV_EVENT_PRESSED) self->pull_start_();
    else if (code == LV_EVENT_PRESSING) self->pull_move_();
    else if (code == LV_EVENT_RELEASED) self->pull_end_(false);
    else if (code == LV_EVENT_PRESS_LOST) self->pull_end_(true);
  }

  static void panel_event_(lv_event_t *event) {
    auto *self = static_cast<Shade *>(lv_event_get_user_data(event));
    const auto code = lv_event_get_code(event);
    if (code == LV_EVENT_PRESSED) self->push_start_();
    else if (code == LV_EVENT_PRESSING) self->push_move_();
    else if (code == LV_EVENT_RELEASED) self->push_end_(false);
    else if (code == LV_EVENT_PRESS_LOST) self->push_end_(true);
  }

  // ----- Pull down from the handle -----

  void pull_start_() {
    if (this->state_ != State::CLOSED || !this->allowed_()) return;
    this->start_ = this->point_();
    this->state_ = State::PULLING;
  }

  void pull_move_() {
    if (this->state_ != State::PULLING) return;
    const int32_t dy = this->point_().y - this->start_.y;
    if (dy <= 0) return;
    // Show the panel only once the finger really moves down.
    if (lv_obj_has_flag(this->panel_, LV_OBJ_FLAG_HIDDEN)) this->show_();
    this->move_(clamp_y(kClosedY + dy));
  }

  void pull_end_(bool lost) {
    if (this->state_ != State::PULLING) return;
    const lv_point_t end = this->point_();
    const int32_t dx = end.x - this->start_.x;
    const int32_t dy = end.y - this->start_.y;
    if (!lost && dy >= kCommitPx && mostly_vertical(dx, dy)) {
      this->animate_(kOpenY, State::OPENING);
    } else if (lv_obj_has_flag(this->panel_, LV_OBJ_FLAG_HIDDEN)) {
      this->state_ = State::CLOSED;  // A tap: nothing was shown.
    } else {
      this->animate_(kClosedY, State::CLOSING);
    }
  }

  // ----- Push up on the open panel -----

  void push_start_() {
    if (this->state_ != State::OPEN) return;
    this->start_ = this->point_();
    this->state_ = State::PUSHING;
  }

  void push_move_() {
    if (this->state_ != State::PUSHING) return;
    const int32_t dy = this->point_().y - this->start_.y;
    this->move_(clamp_y(kOpenY + (dy < 0 ? dy : 0)));
  }

  void push_end_(bool lost) {
    if (this->state_ != State::PUSHING) return;
    const int32_t dy = this->point_().y - this->start_.y;
    if (!lost && -dy >= kCloseDragPx) {
      this->state_ = State::OPEN;  // Let close() run its normal path.
      this->close();
    } else {
      this->animate_(kOpenY, State::OPENING);  // Spring back.
    }
  }

  // ----- Shared helpers -----

  /** Another modal or the navigation menu already owns the screen. */
  bool allowed_() const {
    const auto &nav = usp_lcd_navigation::controller();
    return this->panel_ != nullptr && !nav.modal_open() && !nav.menu_open();
  }

  lv_point_t point_() const {
    lv_point_t point{0, 0};
    auto *input = lv_indev_active();
    if (input != nullptr) lv_indev_get_point(input, &point);
    return point;
  }

  void move_(int32_t y) {
    this->y_ = y;
    lv_obj_set_y(this->panel_, y);
  }

  /** Make the panel visible above the page and block page gestures. */
  void show_() {
    if (this->refresh_) this->refresh_();
    usp_lcd_navigation::hidden(this->panel_, false);
    usp_lcd_navigation::controller().set_modal_root(this->panel_);
  }

  void animate_(int32_t target, State state) {
    this->state_ = state;
    lv_anim_delete(this, nullptr);
    lv_anim_t anim;
    lv_anim_init(&anim);
    lv_anim_set_var(&anim, this);
    lv_anim_set_user_data(&anim, this);
    lv_anim_set_values(&anim, this->y_, target);
    lv_anim_set_duration(&anim, kAnimMs);
    lv_anim_set_path_cb(&anim, lv_anim_path_ease_out);
    lv_anim_set_exec_cb(&anim, [](void *var, int32_t y) {
      static_cast<Shade *>(var)->move_(y);
    });
    lv_anim_set_completed_cb(&anim, [](lv_anim_t *done) {
      static_cast<Shade *>(lv_anim_get_user_data(done))->settle_();
    });
    lv_anim_start(&anim);
  }

  /** Called when an animation reaches its end position. */
  void settle_() {
    if (this->state_ == State::OPENING) {
      this->state_ = State::OPEN;
      // The backdrop appears only after the movement, so it is drawn once.
      usp_lcd_navigation::hidden(this->scrim_, false);
    } else if (this->state_ == State::CLOSING) {
      this->finish_close_();
    }
  }

  void finish_close_() {
    this->state_ = State::CLOSED;
    usp_lcd_navigation::hidden(this->scrim_, true);
    usp_lcd_navigation::hidden(this->panel_, true);
    auto &nav = usp_lcd_navigation::controller();
    if (nav.modal_root() == this->panel_) nav.set_modal_root(nullptr);
  }

  lv_obj_t *handle_{};
  lv_obj_t *panel_{};
  lv_obj_t *scrim_{};
  Callback refresh_{};
  State state_{State::CLOSED};
  lv_point_t start_{0, 0};
  int32_t y_{kClosedY};
};

/** The single shade of the panel. */
inline Shade &shade() {
  static Shade instance;
  return instance;
}

}  // namespace usp_quick_shade
