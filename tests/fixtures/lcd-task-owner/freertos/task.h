#pragma once
#include "freertos/FreeRTOS.h"

using TaskHandle_t = void *;

inline TaskHandle_t xTaskGetCurrentTaskHandle() {
  static thread_local int task_marker;
  return &task_marker;
}
