#pragma once
// Host stand-in for the parts of the navigation controller that the quick
// settings shade uses. The real controller is tested by its own tests.
#include <lvgl.h>

namespace usp_lcd_navigation {

inline void hidden(lv_obj_t *object, bool value) {
  if (object == nullptr) return;
  if (value) lv_obj_add_flag(object, LV_OBJ_FLAG_HIDDEN);
  else lv_obj_remove_flag(object, LV_OBJ_FLAG_HIDDEN);
}

class Controller {
 public:
  void set_modal_root(lv_obj_t *root) { this->modal_root_ = root; }
  lv_obj_t *modal_root() const { return this->modal_root_; }
  bool modal_open() const {
    return this->modal_root_ != nullptr &&
        !lv_obj_has_flag(this->modal_root_, LV_OBJ_FLAG_HIDDEN);
  }
  bool menu_open() const { return this->menu_open_; }
  void reserve(lv_obj_t *object) { this->reserved_ = object; }
  lv_obj_t *reserved() const { return this->reserved_; }
  void set_menu_open(bool value) { this->menu_open_ = value; }

 private:
  lv_obj_t *modal_root_{};
  lv_obj_t *reserved_{};
  bool menu_open_{};
};

inline Controller &controller() {
  static Controller instance;
  return instance;
}

}  // namespace usp_lcd_navigation
