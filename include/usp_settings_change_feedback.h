#pragma once

#include <cstdint>

namespace usp_settings_change_feedback {

enum class Result : uint8_t { Clear, Applied, Unchanged, Rejected };

struct Feedback {
  const char *text;
  uint32_t color;
};

/** Report what the shared setter did, independent of queued flash writes. */
constexpr Feedback message(unsigned language, int result) {
  constexpr const char *text[][3] = {
      {"", "", ""},
      {"Застосовано", "Применено", "Applied"},
      {"Вже вибрано", "Уже выбрано", "Already selected"},
      {"Не вдалося застосувати", "Не удалось применить", "Could not apply"},
  };
  constexpr uint32_t colors[] = {0x91A8B2, 0x4ADE80, 0x91A8B2, 0xF87171};
  if (language >= 3) language = 0;
  if (result < 0 || result >= 4) result = 0;
  return {text[result][language], colors[result]};
}

}  // namespace usp_settings_change_feedback
