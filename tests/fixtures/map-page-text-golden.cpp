#include "usp_map_page_text.h"
#include <cassert>
#include <cstring>
#include <iostream>
using usp_map_page_text::Label;
constexpr const char *EXPECTED[3][8] = {
  {"Мапа тривог", "Україна", "Мапа регіонів", "Дані буде підключено", "Обраний регіон", "Київ", "Загроза", "Температура"},
  {"Карта тревог", "Украина", "Карта регионов", "Данные будут подключены", "Выбранный регион", "Киев", "Угроза", "Температура"},
  {"Alert map", "Ukraine", "Regional map", "Data layer will be connected", "Selected region", "Kyiv", "Threat", "Temperature"}
};
constexpr Label KEYS[8] = {Label::PAGE_TITLE, Label::COUNTRY, Label::REGIONAL_MAP, Label::LAYER_PLACEHOLDER, Label::SELECTED_REGION, Label::KYIV, Label::THREAT, Label::TEMPERATURE};
int main() {
  unsigned checked = 0;
  for (unsigned language = 0; language < 256; ++language) {
    for (unsigned key = 0; key < 8; ++key) {
      const auto actual = usp_map_page_text::label(language, KEYS[key]);
      assert(std::strcmp(actual.c_str(), EXPECTED[language < 3 ? language : 0][key]) == 0);
      ++checked;
    }
    assert(std::strcmp(usp_map_page_text::label(language, static_cast<Label>(255)).c_str(), "") == 0);
  }
  std::cout << "MAP_PAGE_TEXT_NATIVE=PASS checked=" << checked << std::endl;
}
