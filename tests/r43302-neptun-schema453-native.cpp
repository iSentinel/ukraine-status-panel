#include "neptun_alert_parser.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <string>

using esphome::usp_neptun::AlertScanner;
using esphome::usp_neptun::region_alert_index;

AlertScanner parse(const std::string &text, size_t chunk) {
  AlertScanner parser;
  for (size_t index = 0; index < text.size(); index += chunk) {
    const size_t bytes = std::min(chunk, text.size() - index);
    parser.feed(text.data() + index, bytes);
  }
  return parser;
}

void malformed_both_arrays() {
  const std::array<std::string, 12> invalid{{
    R"({"raions":[],"oblasts":[{"name":"Київ"}]})",
    R"({"raions":[],"oblasts":[{"name":"Київ","level":null}]})",
    R"({"raions":[],"oblasts":[{"name":"Київ","level":false}]})",
    R"({"raions":[],"oblasts":[{"name":"Київ","level":42}]})",
    R"({"raions":[],"oblasts":[{"name":4,"level":"red"}]})",
    R"({"raions":[],"oblasts":[{"name":null,"level":"red"}]})",
    R"({"raions":{},"oblasts":[]})",
    R"({"raions":[],"oblasts":null})",
    R"({"raions":[],"oblasts":[{"name":"Київ","level":"red","level":"yellow"}]})",
    R"({"raions":[],"oblasts":[],"oblasts":[]})",
    R"({"raions":[],"oblasts":[{"name":"Київ","level":"red",}]})",
    R"({"raions":[],"oblasts":[true]})",
  }};
  for (size_t chunk : {1U, 2U, 7U, 39U, 4096U}) {
    for (const auto &body : invalid) {
      const auto scanner = parse(body, chunk);
      assert(!scanner.complete());
    }
  }
  std::puts("R43302_OBLAST_SCHEMA_BAD=PASS invalid12 chunks5 cases60");
}

void valid_both_arrays() {
  const std::string valid = R"({"raions":[{"name":"Київ","level":"red"}],)"
      R"("oblasts":[{"oblast":"Київська область","level":"yellow"}]})";
  for (size_t chunk : {1U, 2U, 7U, 39U, 4096U}) {
    const auto scanner = parse(valid, chunk);
    assert(scanner.complete());
    assert(scanner.result().entries == 2);
    assert(scanner.result().levels[region_alert_index(31)] == 2);
    assert(scanner.result().levels[region_alert_index(14)] == 1);
  }
  const auto empty = parse(R"({"raions":[],"oblasts":[]})", 1);
  assert(empty.complete() && empty.result().entries == 0);
  std::puts("R43302_OBLAST_SCHEMA_GOOD=PASS both_regions=5 empty=1");
}

int main() {
  malformed_both_arrays();
  valid_both_arrays();
  std::puts("R43302_NESTED_SCHEMA453=PASS invalid60 valid6");
}
