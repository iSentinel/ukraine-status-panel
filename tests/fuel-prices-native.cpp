// Desktop test for the fuel price reader (components/usp_fuel).
// Feeds a copy of the Minfin table layout in pieces of different sizes and
// checks names, prices, the date, price changes and the region pages.
// An optional argument is a saved real page; it must also be read fully.
#include "fuel_regions.h"
#include "fuel_table.h"
#include "fuel_table_scanner.h"

#include <cassert>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>

using namespace esphome::usp_fuel;

namespace {

// Same structure as the real page on 14.12.2026, shortened. Before the
// table there is a menu with the word "Оператори" and a stray table.
const char *const kPage = R"HTML(<html><body>
<a href='/x/'>Оператори ГРМ</a><table><tr><td>Оператор</td></tr>
<tr><td>noise</td></tr></table>
<div class='sort1-table' id='tm-table'>
<table border=0 class='zebra'>
<caption>Полтавська обл.&nbsp;&mdash; ціни операторів на&nbsp;14.12.2026 <span>(грн./літр)</span></caption>
<tr><th colspan=2 align='left'><span>Оператор</span></th><th><a href='?sort=a96' onclick="return x('a','b')">А&nbsp;95+</a></th><th><a>А&nbsp;95</a></th><th><a>А&nbsp;92</a></th><th><a>ДП</a></th><th><a>Газ</a></th></tr>
<tr><td align='left'><a href='/bars/'>BARS</a></td><td style='padding:3px'><br></td><td>75,90</td><td>74,50</td><td><br></td><td>86,90</td><td>56,84</td></tr>
<tr><td><a>БРСМ-Нафта</a></td><td><br></td><td><br></td><td>74,99</td><td><br></td><td>88,99</td><td>57,69</td></tr>
<tr><td><a>A &amp; B</a></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><td><a>СВОЇ</a></td><td><br></td><td><br></td><td>79,90</td><td>77,90</td><td>94,90</td><td>59,90</td></tr>
</table>
<table><tr><td>after</td><td>1,00</td></tr></table>
</div></body></html>)HTML";

FuelTableScanner scan(const std::string &text, size_t chunk) {
  FuelTableScanner scanner;
  for (size_t index = 0; index < text.size(); index += chunk)
    scanner.feed(text.data() + index, std::min(chunk, text.size() - index));
  return scanner;
}

uint16_t price(const FuelTable &table, size_t row, Fuel fuel) {
  return table.rows[row].kopecks[static_cast<size_t>(fuel)];
}

void reads_table() {
  for (size_t chunk : {1U, 3U, 17U, 4096U}) {
    const auto scanner = scan(kPage, chunk);
    const FuelTable &table = scanner.table();
    assert(scanner.complete());
    // The row "A & B" has no prices and is skipped.
    assert(table.count == 3 && table.dropped == 0);
    assert(std::strcmp(table.date, "14.12.2026") == 0);
    assert(std::strcmp(table.rows[0].name, "BARS") == 0);
    assert(price(table, 0, Fuel::A95_PLUS) == 7590);
    assert(price(table, 0, Fuel::A95) == 7450);
    assert(price(table, 0, Fuel::A92) == 0);
    assert(price(table, 0, Fuel::DIESEL) == 8690);
    assert(price(table, 0, Fuel::LPG) == 5684);
    assert(std::strcmp(table.rows[1].name, "БРСМ-Нафта") == 0);
    assert(price(table, 1, Fuel::A95_PLUS) == 0);
    assert(std::strcmp(table.rows[2].name, "СВОЇ") == 0);
    assert(price(table, 2, Fuel::A92) == 7790);
    assert(table.lowest(Fuel::A95) == 7450);
    assert(table.lowest(Fuel::A92) == 7790);
  }
}

void rejects_bad_input() {
  assert(parse_kopecks("75,90") == 7590 && parse_kopecks("75.9") == 0);
  assert(parse_kopecks("") == 0 && parse_kopecks("-") == 0);
  assert(parse_kopecks("75,901") == 0 && parse_kopecks("0,00") == 0);
  assert(fuel_column("А 95+") == 0 && fuel_column("A 95") == -1);  // Latin A.
  // A page without the table, or a cut page, is not complete.
  assert(!scan("<html><table><tr><td>x</td></tr></table></html>", 7).complete());
  const std::string page(kPage);
  assert(!scan(page.substr(0, page.find("СВОЇ")), 5).complete());
}

void long_names_stay_valid_utf8() {
  // 40 Cyrillic letters (80 bytes) must be cut on a letter boundary.
  std::string name;
  for (int index = 0; index < 40; ++index) name += "Ж";
  const std::string page = std::string("<table><tr><th>Оператор</th><th>ДП</th></tr>") +
      "<tr><td>" + name + "</td><td>90,00</td></tr></table>";
  const auto scanner = scan(page, 1);
  assert(scanner.complete());
  const size_t length = std::strlen(scanner.table().rows[0].name);
  assert(length == 30 && length % 2 == 0);
}

void price_changes() {
  const auto today = scan(kPage, 4096).table();
  FuelTable yesterday = today;
  yesterday.rows[0].kopecks[static_cast<size_t>(Fuel::A95)] = 7400;
  assert(price_change(today, yesterday, 0, Fuel::A95) == 50);
  assert(price_change(today, yesterday, 0, Fuel::A92) == 0);
  std::strcpy(yesterday.rows[0].name, "Other");
  assert(price_change(today, yesterday, 0, Fuel::A95) == 0);
}

void region_pages() {
  assert(std::strcmp(region_slug(19), "poltavskaya") == 0);
  assert(std::strcmp(region_slug(31), "kievskaya") == 0);  // Kyiv city.
  assert(region_slug(16) == nullptr);    // Luhansk: no Minfin page.
  assert(region_slug(9999) == nullptr);  // Crimea.
  assert(region_slug(0) == nullptr);
}

void real_page(const char *path) {
  std::ifstream file(path, std::ios::binary);
  const std::string raw((std::istreambuf_iterator<char>(file)), {});
  const auto scanner = scan(raw, 1460);
  assert(scanner.complete());
  const FuelTable &table = scanner.table();
  assert(table.count >= 5 && table.date[0] != '\0');
  std::printf("FUEL_LIVE_PAGE=PASS bytes=%u rows=%u date=%s first=%s A95=%u\n",
              scanner.bytes(), table.count, table.date, table.rows[0].name,
              price(table, 0, Fuel::A95));
}

}  // namespace

int main(int argc, char **argv) {
  reads_table();
  rejects_bad_input();
  long_names_stay_valid_utf8();
  price_changes();
  region_pages();
  for (int index = 1; index < argc; ++index) real_page(argv[index]);
  std::puts("FUEL_PRICES=PASS table chunks utf8 changes regions");
  return 0;
}
