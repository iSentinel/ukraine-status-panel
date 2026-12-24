#include <cassert>
#include <cstring>
#include <iostream>
#include "usp_history_text.h"

static const char *golden[3][7] = {
  {"Історія / статистика", "Доступність живлення", "Факт мережі проти графіка", "Події відключень", "Історії ще немає", "Якість даних", "Очікування"},
  {"История / статистика", "Доступность питания", "Факт сети против графика", "События отключений", "Истории пока нет", "Качество данных", "Ожидание"},
  {"History / statistics", "Power availability", "Match factual mains vs schedule", "Outage events", "No history yet", "Data quality", "Waiting"}
};

int main() {
  const usp_history_text::Label keys[] = {
    usp_history_text::Label::HISTORY_STATS,
    usp_history_text::Label::POWER_AVAILABILITY,
    usp_history_text::Label::MAINS_VS_SCHEDULE,
    usp_history_text::Label::OUTAGE_EVENTS,
    usp_history_text::Label::NO_HISTORY,
    usp_history_text::Label::DATA_QUALITY,
    usp_history_text::Label::WAITING,
  };
  unsigned checked = 0;
  for (unsigned language = 0; language < 256; ++language) {
    const unsigned old = language < 3 ? language : 0;
    for (unsigned index = 0; index < 7; ++index) {
      assert(std::strcmp(golden[old][index], usp_history_text::label(language, keys[index]).c_str()) == 0);
      ++checked;
    }
  }
  assert(std::strcmp("", usp_history_text::label(0, static_cast<usp_history_text::Label>(99)).c_str()) == 0);
  assert(checked == 1792);
  std::cout << "HISTORY_TEXT_CATALOG_NATIVE=PASS checked=" << checked << std::endl;
}
