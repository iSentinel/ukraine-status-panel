#pragma once
// Fuel price table of one region, as published by Minfin
// (https://index.minfin.com.ua/ua/markets/fuel/reg/<region>/).
//
// Prices are stored in kopecks (74.50 UAH = 7450) to avoid rounding
// problems. A price of 0 means "this operator does not sell this fuel".

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace esphome::usp_fuel {

// Fuel kinds in the same order as the Minfin table columns.
enum class Fuel : uint8_t { A95_PLUS = 0, A95, A92, DIESEL, LPG };
static constexpr size_t FUEL_COUNT = 5;

// Enough rows for the largest region seen so far (Kyiv region: 18).
static constexpr size_t FUEL_ROW_CAPACITY = 24;
// Operator names are short ("Parallel", "БРСМ-Нафта"); UTF-8 bytes + end.
static constexpr size_t FUEL_NAME_CAPACITY = 32;

// One operator (petrol station network) and its prices.
struct FuelRow {
  char name[FUEL_NAME_CAPACITY]{};
  std::array<uint16_t, FUEL_COUNT> kopecks{};
};

// The whole table plus the date written above it ("14.12.2026").
struct FuelTable {
  std::array<FuelRow, FUEL_ROW_CAPACITY> rows{};
  uint8_t count{0};
  uint8_t dropped{0};  // Rows that did not fit into the capacity.
  char date[11]{};

  // Find an operator by its exact name, or return nullptr.
  const FuelRow *find(const char *name) const {
    for (size_t index = 0; index < count; ++index) {
      if (std::strcmp(rows[index].name, name) == 0) return &rows[index];
    }
    return nullptr;
  }

  // Lowest price of one fuel over all operators, 0 when nobody sells it.
  uint16_t lowest(Fuel fuel) const {
    uint16_t best = 0;
    for (size_t index = 0; index < count; ++index) {
      const uint16_t price = rows[index].kopecks[static_cast<size_t>(fuel)];
      if (price != 0 && (best == 0 || price < best)) best = price;
    }
    return best;
  }
};

// Price change of one operator and fuel compared with an older table.
// Returns 0 when the price is unknown in either table.
inline int32_t price_change(const FuelTable &now, const FuelTable &before,
                            size_t row, Fuel fuel) {
  if (row >= now.count) return 0;
  const FuelRow *old_row = before.find(now.rows[row].name);
  if (old_row == nullptr) return 0;
  const size_t column = static_cast<size_t>(fuel);
  const int32_t new_price = now.rows[row].kopecks[column];
  const int32_t old_price = old_row->kopecks[column];
  if (new_price == 0 || old_price == 0) return 0;
  return new_price - old_price;
}

}  // namespace esphome::usp_fuel
