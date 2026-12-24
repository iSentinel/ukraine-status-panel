      #pragma once
      namespace usp_alarm_controls_text {
      enum class Label : unsigned { CLOCK = 0, TIME = 1, REPEAT = 2, NOTE = 3, SOUND_ON = 4, SOUND_OFF = 5, ON = 6, OFF = 7, SAVE = 8, NOTIFY_SOUND_ON = 9, NOTIFY_SOUND_OFF = 10, DISMISS = 11, SNOOZE = 12, SOUND_ENDED = 13 };
      inline constexpr const char *LABELS[14][3] = {
        {"Годинник", "Часы", "Clock"},
{"Час", "Время", "Time"},
{"Повтор", "Повтор", "Repeat"},
{"Після «Зберегти» · Час Києва · Звук будильника окремо", "После «Сохранить» · Время Киева · Звук будильника отдельно", "Changes need Save · Kyiv time · Alarm sound is separate"},
{"Звук: увімк", "Звук: вкл", "Sound: on"},
{"Звук: вимк", "Звук: выкл", "Sound: off"},
{"Увімк", "Вкл", "On"},
{"Вимк", "Выкл", "Off"},
{"Зберегти", "Сохранить", "Save"},
{"Звук будильника увімкнено", "Звук будильника включён", "Alarm sound on"},
{"Звук будильника вимкнено", "Звук будильника выключен", "Alarm sound off"},
{"Закрити", "Закрыть", "Dismiss"},
{"Ще 10 хвилин", "Ещё 10 минут", "10 more minutes"},
{"Звук вимкнувся сам через 10 хвилин", "Звук выключился сам через 10 минут", "Sound stopped after 10 minutes"}
      };
      constexpr unsigned language_index(unsigned language) { return language < 2 ? language : 2; }
      constexpr const char *label(unsigned language, Label key) {
        const auto index = static_cast<unsigned>(key);
        return index < 14 ? LABELS[index][language_index(language)] : "";
      }
      }  // namespace usp_alarm_controls_text
