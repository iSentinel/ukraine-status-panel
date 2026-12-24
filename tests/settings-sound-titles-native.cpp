#include "usp_settings_sound_titles.h"

#include <cassert>
#include <cstring>
#include <cstdio>

using namespace usp_settings_sound_titles;
int main() {
  for (unsigned lang = 0; lang != 3; ++lang) {
    assert(std::strlen(interface_title(lang)) != 0);
    assert(std::strlen(alarm_title(lang)) != 0);
    assert(std::strcmp(interface_title(lang), alarm_title(lang)) != 0);
  }
  assert(std::strcmp(interface_title(99), interface_title(0)) == 0);
  assert(std::strcmp(alarm_title(99), alarm_title(0)) == 0);
  std::puts("R43313_SOUND_TITLES_NATIVE=PASS 2_titles languages3 distinct=1");
}
