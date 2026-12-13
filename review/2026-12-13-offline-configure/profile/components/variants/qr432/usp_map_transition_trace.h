#pragma once

#include "lvgl.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

namespace usp_map_transition_trace {

// Observe only the first render following a Map screen load.
class Trace {
 public:
  bool begin(lv_display_t *display, int from, int to) {
    finish("superseded");
    if (display == nullptr || from == to || (!map(from) && !map(to))) return false;
    display_ = display;
    screen_ = lv_display_get_screen_active(display);
    from_ = from;
    to_ = to;
    loaded_ms_ = esphome::millis();
    rendering_ = false;
    complete_ = false;
    lv_display_add_event_cb(display_, event_, LV_EVENT_RENDER_START, this);
    lv_display_add_event_cb(display_, event_, LV_EVENT_REFR_READY, this);
    ESP_LOGI("usp.map.trace", "MAP_LOAD from=%d to=%d ms=%lu", from_, to_,
             static_cast<unsigned long>(loaded_ms_));
    return true;
  }

  void finish(const char *reason) {
    if (display_ == nullptr) return;
    lv_display_remove_event_cb_with_user_data(display_, event_, this);
    if (!complete_) {
      ESP_LOGI("usp.map.trace", "MAP_FRAME_MISSING from=%d to=%d load_ms=%lu reason=%s",
               from_, to_, static_cast<unsigned long>(loaded_ms_), reason);
    }
    display_ = nullptr;
    screen_ = nullptr;
  }

 private:
  static bool map(int page) { return page == 1 || page == 6; }

  static void event_(lv_event_t *event) {
    auto *trace = static_cast<Trace *>(lv_event_get_user_data(event));
    trace->observe_(lv_event_get_code(event));
  }

  void observe_(lv_event_code_t code) {
    if (complete_ || lv_display_get_screen_active(display_) != screen_) return;
    if (code == LV_EVENT_RENDER_START) {
      rendering_ = true;
      render_ms_ = esphome::millis();
      return;
    }
    if (!rendering_) return;
    complete_ = true;
    const auto now = esphome::millis();
    ESP_LOGI("usp.map.trace",
             "MAP_FRAME from=%d to=%d load_ms=%lu first_ms=%lu render_ms=%lu",
             from_, to_, static_cast<unsigned long>(loaded_ms_),
             static_cast<unsigned long>(now - loaded_ms_),
             static_cast<unsigned long>(now - render_ms_));
  }

  lv_display_t *display_{};
  lv_obj_t *screen_{};
  int from_{}, to_{};
  uint32_t loaded_ms_{}, render_ms_{};
  bool rendering_{}, complete_{};
};

inline Trace &observer() {
  static Trace instance;
  return instance;
}

}  // namespace usp_map_transition_trace
