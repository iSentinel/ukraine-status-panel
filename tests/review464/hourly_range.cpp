#include "usp_review464_ui.h"
#include <cassert>
#include <limits>
#include <iostream>

/** Exercise real display values independently of the chart's padded axis. */
int main() {
  usp_forecast_view::View view;
  view.time_valid = true;
  const char *empty[] = {"Немає погодинних даних", "Нет почасового прогноза", "No hourly forecast"};
  for (uint8_t language = 0; language < 3; ++language) {
    view.language = language;
    assert(usp_review464_ui::hourly_range(view) == empty[language]);
  }
  view.points[1].available = true;
  view.points[1].temperature = -3;
  assert(usp_review464_ui::hourly_range(view) == "24h · -3°C");
  view.points[10] = view.points[1];
  assert(usp_review464_ui::hourly_range(view) == "24h · -3°C");
  view.points[10].temperature = 7;
  view.points[15].available = true;
  view.points[15].temperature = std::numeric_limits<float>::quiet_NaN();
  assert(usp_review464_ui::hourly_range(view) == "24h · -3 .. 7°C");
  std::cout << "hourly ranges OK\n";
}
