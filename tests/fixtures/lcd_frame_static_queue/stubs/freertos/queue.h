#pragma once

#include "freertos/FreeRTOS.h"

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <mutex>

struct StaticQueue_t {
  std::mutex lock;
  uint8_t *items = nullptr;
  UBaseType_t length = 0;
  UBaseType_t item_size = 0;
  UBaseType_t head = 0;
  UBaseType_t tail = 0;
  UBaseType_t count = 0;
};
using QueueHandle_t = StaticQueue_t *;

inline QueueHandle_t xQueueCreateStatic(UBaseType_t length,
                                        UBaseType_t item_size,
                                        uint8_t *buffer,
                                        StaticQueue_t *queue) {
  if (length == 0 || item_size == 0 || !buffer || !queue) return nullptr;
  std::lock_guard<std::mutex> lock(queue->lock);
  queue->items = buffer;
  queue->length = length;
  queue->item_size = item_size;
  queue->head = queue->tail = queue->count = 0;
  return queue;
}

inline BaseType_t xQueueSendFromISR(QueueHandle_t queue,
                                    const void *item,
                                    BaseType_t *woken) {
  if (!queue || !item || !woken) return pdFALSE;
  std::lock_guard<std::mutex> lock(queue->lock);
  if (queue->count == queue->length) return pdFALSE;
  std::memcpy(queue->items + queue->head * queue->item_size,
              item, queue->item_size);
  queue->head = (queue->head + 1) % queue->length;
  ++queue->count;
  *woken = pdFALSE;
  return pdTRUE;
}

inline BaseType_t xQueueReceive(QueueHandle_t queue, void *item,
                                TickType_t timeout) {
  if (!queue || !item || timeout != 0) return pdFALSE;
  std::lock_guard<std::mutex> lock(queue->lock);
  if (queue->count == 0) return pdFALSE;
  std::memcpy(item, queue->items + queue->tail * queue->item_size,
              queue->item_size);
  queue->tail = (queue->tail + 1) % queue->length;
  --queue->count;
  return pdTRUE;
}
