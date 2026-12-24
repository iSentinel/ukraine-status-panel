#pragma once

/**
 * Outage schedule titles that name the city.
 *
 * The schedule is always loaded for Kyiv, whatever region is selected on the
 * map, so the title must say which city it describes.
 */
namespace usp_outage_area_text {

/** Unknown languages use English, as on the rest of the Home page. */
constexpr unsigned language_index(unsigned language) {
  return language < 2 ? language : 2;
}

/** Title of the small schedule card on the Home page. */
constexpr const char *home_title(unsigned language) {
  constexpr const char *titles[] = {
      "Відключення · Київ", "Отключения · Киев", "Outages · Kyiv"};
  return titles[language_index(language)];
}

/** Title of the schedule panel on the Power page. */
constexpr const char *power_title(unsigned language) {
  constexpr const char *titles[] = {
      "ГРАФІК · КИЇВ", "ГРАФИК · КИЕВ", "SCHEDULE · KYIV"};
  return titles[language_index(language)];
}

}  // namespace usp_outage_area_text
