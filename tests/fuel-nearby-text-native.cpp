// Desktop test for the screen texts of nearby threats and fuel prices
// (include/usp_nearby_text.h and include/usp_fuel_text.h).
#include "usp_fuel_text.h"
#include "usp_nearby_text.h"

#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>

using namespace esphome::usp_neptun;
using esphome::usp_fuel::Fuel;
using esphome::usp_fuel::FuelTable;

namespace {

NearbyThreat threat(ThreatPointKind kind, float km, uint16_t bearing,
                    Approach approach) {
  NearbyThreat item;
  item.point.kind = kind;
  item.distance_km = km;
  item.bearing_deg = bearing;
  item.approach = approach;
  return item;
}

void nearby_lines() {
  const NearbyThreat items[2] = {
      threat(ThreatPointKind::UAV, 17.6f, 44, Approach::TOWARDS),
      threat(ThreatPointKind::KAB, 64.2f, 181, Approach::UNKNOWN)};
  usp_nearby_text::Input input{true, true, 2, items};
  assert(usp_nearby_text::line(input, 0) ==
         "Поруч: БпЛА 18 км Пн-Сх, до вас · КАБ 64 км Пд");
  assert(usp_nearby_text::line(input, 2) ==
         "Nearby: Drone 18 km NE, towards you · Glide bomb 64 km S");
  assert(usp_nearby_text::color(input) == 0xF87171);
  input.items = items + 1;
  input.count = 1;
  assert(usp_nearby_text::color(input) == 0xF8FAFC);
  input.count = 0;
  assert(usp_nearby_text::line(input, 1) == "Целей ближе 300 км нет");
  input.fresh = false;
  assert(usp_nearby_text::line(input, 0) == "Цілі поруч: немає свіжих даних");
  input.home_valid = false;
  assert(std::string(usp_nearby_text::line(input, 2)).find("weather city") !=
         std::string::npos);
  assert(std::strcmp(usp_nearby_text::direction(359, 2), "N") == 0);
  assert(std::strcmp(usp_nearby_text::direction(270, 0), "Зх") == 0);
}

FuelTable sample_table(const char *date, uint16_t a95) {
  FuelTable table;
  std::strcpy(table.date, date);
  std::strcpy(table.rows[0].name, "BARS");
  table.rows[0].kopecks = {7590, a95, 0, 8690, 5684};
  std::strcpy(table.rows[1].name, "WOG");
  table.rows[1].kopecks = {8590, 8290, 0, 9590, 5990};
  table.count = 2;
  return table;
}

void fuel_texts() {
  const FuelTable today = sample_table("14.12.2026", 7450);
  const FuelTable before = sample_table("13.12.2026", 7420);
  usp_fuel_text::Input input{true, true, true, &today, &before};
  assert(usp_fuel_text::shade_line(input, 0) ==
         "Пальне: А-95 від 74,50 · ДП від 86,90 · Газ від 56,84");
  assert(usp_fuel_text::window_title(input, 2) == "Fuel prices · 14.12.2026");
  assert(usp_fuel_text::names_column(input, 1) == "Сеть\nBARS\nWOG");
  assert(usp_fuel_text::price_column(input, Fuel::A95) ==
         "А-95\n74,50 +0,30\n82,90");
  assert(usp_fuel_text::price_column(input, Fuel::A92) == "А-92\n-\n-");
  assert(usp_fuel_text::change(-125) == " -1,25");
  assert(usp_fuel_text::source_note(input, 0).find("зміна від 13.12.2026") !=
         std::string::npos);
  input = {false, true, true, nullptr, nullptr};
  assert(usp_fuel_text::shade_line(input, 2) == "Fuel: loading prices...");
  input.fetch_ok = false;
  assert(usp_fuel_text::shade_line(input, 2) == "Fuel: could not load prices");
  input.supported = false;
  assert(usp_fuel_text::shade_line(input, 0).find("Мінфін") != std::string::npos);
}

}  // namespace

int main() {
  nearby_lines();
  fuel_texts();
  std::puts("FUEL_NEARBY_TEXT=PASS nearby fuel");
  return 0;
}
