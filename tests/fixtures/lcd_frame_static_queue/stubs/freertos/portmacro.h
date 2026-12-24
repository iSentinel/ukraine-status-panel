#pragma once
#include <mutex>
struct portMUX_TYPE { std::mutex lock; };
#define portMUX_INITIALIZER_UNLOCKED {}
inline void portENTER_CRITICAL_ISR(portMUX_TYPE *mux) { mux->lock.lock(); }
inline void portEXIT_CRITICAL_ISR(portMUX_TYPE *mux) { mux->lock.unlock(); }
inline void portENTER_CRITICAL(portMUX_TYPE *mux) { mux->lock.lock(); }
inline void portEXIT_CRITICAL(portMUX_TYPE *mux) { mux->lock.unlock(); }
