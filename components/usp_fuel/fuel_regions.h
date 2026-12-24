#pragma once
// Which Minfin page belongs to which panel region.
//
// Region numbers are the panel's own region ids (the same numbers as in
// components/usp_neptun/neptun_alert_parser.cpp). Minfin has no page for
// Luhansk region and Crimea, so those return nullptr. Minfin has no
// separate page for Kyiv city either; /reg/kiev/ shows the Kyiv region
// table, so the city uses the region page.

#include <cstdint>

namespace esphome::usp_fuel {

struct RegionPage {
  uint16_t region_id;
  const char *slug;  // Last part of the Minfin address.
};

inline constexpr RegionPage REGION_PAGES[] = {
    {3, "hmelnickaya"},       {4, "vinnickaya"},      {5, "rovenskaya"},
    {8, "volynskaya"},        {9, "dnepropetrovskaya"},
    {10, "zhitomirskaya"},    {11, "zakarpatskaya"},  {12, "zaporozhskaya"},
    {13, "ivanofrankovskaya"}, {14, "kievskaya"},     {15, "kirovogradskaya"},
    {17, "nikolaevskaya"},    {18, "odesskaya"},      {19, "poltavskaya"},
    {20, "sumskaya"},         {21, "ternopolskaya"},  {22, "harkovskaya"},
    {23, "hersonskaya"},      {24, "cherkasskaya"},   {25, "chernigovskaya"},
    {26, "chernovickaya"},    {27, "lvovskaya"},      {28, "doneckaya"},
    {31, "kievskaya"},
};

// Return the Minfin page name for a region, or nullptr if there is none.
inline const char *region_slug(uint16_t region_id) {
  for (const auto &page : REGION_PAGES) {
    if (page.region_id == region_id) return page.slug;
  }
  return nullptr;
}

}  // namespace esphome::usp_fuel
