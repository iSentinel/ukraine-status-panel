const uint8_t lang = id(ui_language) < 3 ? id(ui_language) : 0;
const char *labels[] = {
    "Кімната · 24г",
    "Комната · 24ч",
    "Room \u00b7 24h"};
usp_lcd_navigation::button_text(
    id(weather_room_button), labels[lang]);
usp_lcd_navigation::button_text(
    id(fullscreen_weather_room_button), labels[lang]);