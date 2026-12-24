#pragma once

namespace usp_settings_sound_titles {

/** Separate interface click sounds from personal alarm audio. */
constexpr const char *interface_title(unsigned language) {
  constexpr const char *names[3] = {
      "Звуки інтерфейсу",
      "Звуки интерфейса",
      "Interface sounds",
  };
  return names[language < 3 ? language : 0];
}

constexpr const char *alarm_title(unsigned language) {
  constexpr const char *names[3] = {
      "Звук будильників",
      "Звук будильников",
      "Alarm sounds",
  };
  return names[language < 3 ? language : 0];
}
}  // namespace usp_settings_sound_titles
