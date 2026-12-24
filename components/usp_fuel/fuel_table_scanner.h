#pragma once
// Reads the Minfin regional fuel price page piece by piece.
//
// The page is about 160 KB of HTML, so it is never kept in memory. Every
// received chunk goes to feed(); the scanner only follows the table tags
// (<table>, <caption>, <tr>, <td>, <th>) and keeps the few cells it needs.
//
// The price table is recognised by its first header cell "Оператор".
// Its columns are found by their titles ("А 95+", "А 95", "А 92", "ДП",
// "Газ"), so a new column order on the site does not mix up the prices.
// The idea follows the MIT-licensed Ukraine Fuel Prices project
// (https://github.com/serg-ill/ukraine-fuel-prices, providers.py).

#include "fuel_table.h"

#include <array>
#include <cstddef>
#include <cstdint>

namespace esphome::usp_fuel {

class FuelTableScanner {
 public:
  void feed(const char *data, size_t len);

  // True when the whole price table was read and has at least one row.
  bool complete() const {
    return header_seen_ && table_closed_ && !overflow_ && table_.count > 0;
  }
  bool overflow() const { return overflow_; }
  uint32_t bytes() const { return bytes_; }
  const FuelTable &table() const { return table_; }

 private:
  // Pages larger than this are treated as broken.
  static constexpr uint32_t MAX_BODY_BYTES = 524288;
  static constexpr size_t MAX_COLUMNS = 10;
  static constexpr size_t TAG_CAPACITY = 48;
  static constexpr size_t CAPTION_CAPACITY = 160;

  enum class Mode : uint8_t { TEXT, TAG, ENTITY };

  struct Cell {
    uint8_t column{0};
    char text[FUEL_NAME_CAPACITY]{};
  };

  void process_(char value);
  void tag_char_(char value);
  void entity_char_(char value);
  void text_char_(char value);
  void finish_tag_();
  void open_tag_(const char *name);
  void close_tag_(const char *name);
  void start_cell_();
  void finish_cell_();
  void finish_row_();
  void read_header_();
  void read_prices_();
  void read_caption_date_();
  bool collecting_() const { return in_cell_ || in_caption_; }

  FuelTable table_{};
  Mode mode_{Mode::TEXT};
  uint32_t bytes_{0};
  bool overflow_{false};
  bool header_seen_{false};
  bool table_closed_{false};
  bool in_cell_{false};
  bool in_caption_{false};
  bool pending_space_{false};
  // Text of the tag being read, for example "td colspan=2".
  char tag_[TAG_CAPACITY]{};
  size_t tag_len_{0};
  // Name of an "&...;" character reference, for example "nbsp".
  char entity_[10]{};
  size_t entity_len_{0};
  // Text of the cell (or caption) being read.
  char text_[CAPTION_CAPACITY]{};
  size_t text_len_{0};
  size_t text_limit_{0};
  // Cells of the current row and the next free column number.
  std::array<Cell, MAX_COLUMNS> cells_{};
  uint8_t cell_count_{0};
  uint8_t next_column_{0};
  uint8_t cell_span_{1};
  // Which fuel each column holds; -1 means "not a fuel column".
  std::array<int8_t, MAX_COLUMNS> fuel_of_column_{};
  // Date of the most recent caption, used when the table is found.
  char caption_date_[11]{};
};

// Turn "75,90" or "75.90" into 7590 kopecks; anything else gives 0.
uint16_t parse_kopecks(const char *text);

// Return the fuel column index for a header title, or -1.
int8_t fuel_column(const char *title);

}  // namespace esphome::usp_fuel
