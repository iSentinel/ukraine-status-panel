#include "usp_ui_room_quality_palette458.h"

#include <cassert>
#include <cstdint>
#include <cstdio>

using usp_room_sensor_health::State;
namespace palette = usp_ui_room_quality_palette458;

static_assert(palette::temperature(false) == 0xF8FAFC);
static_assert(palette::temperature(true) == 0xFACC15);
static_assert(palette::humidity(false) == 0x38BDF8);
static_assert(palette::humidity(true) == 0xFACC15);
static_assert(palette::status(State::Live) == 0x4ADE80);
static_assert(palette::status(State::Missing) == 0x91A8B2);
static_assert(palette::status(State::Failed) == 0xFACC15);
static_assert(palette::status(State::Waiting) == 0xFACC15);

int main() {
  int scenarios = 0;
  for (auto state : {State::Missing, State::Waiting,
                     State::Live, State::Failed}) {
    for (bool cached : {false, true}) {
      const uint32_t temperature = cached ? 0xFACC15 : 0xF8FAFC;
      const uint32_t humidity = cached ? 0xFACC15 : 0x38BDF8;
      const uint32_t status = state == State::Live ? 0x4ADE80
          : (state == State::Missing ? 0x91A8B2 : 0xFACC15);
      assert(palette::temperature(cached) == temperature);
      assert(palette::humidity(cached) == humidity);
      assert(palette::status(state) == status);
      ++scenarios;
    }
  }
  assert(scenarios == 8);
  std::puts("R43312_ROOM458_NATIVE=PASS states=4 variants=8 rgb_unchanged");
}
