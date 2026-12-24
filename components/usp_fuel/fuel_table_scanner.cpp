#include "fuel_table_scanner.h"

#include <cctype>
#include <cstring>

namespace esphome::usp_fuel {

namespace {

// Column titles of the Minfin table, in the order of enum Fuel.
// The letter "А" is Cyrillic, exactly as on the site.
constexpr const char *FUEL_TITLES[FUEL_COUNT] = {
    "А 95+", "А 95", "А 92", "ДП", "Газ"};

constexpr const char OPERATOR_TITLE[] = "Оператор";

bool is_space(char value) {
  return value == ' ' || value == '\t' || value == '\n' || value == '\r';
}

bool is_digit(char value) { return value >= '0' && value <= '9'; }

// Copy the tag name ("td", "/tr" -> "tr") in lower case.
void tag_name(const char *tag, char *name, size_t capacity) {
  size_t length = 0;
  for (const char *cursor = tag; *cursor != '\0' && length + 1 < capacity;
       ++cursor) {
    const char value = *cursor;
    if (!std::isalnum(static_cast<unsigned char>(value))) break;
    name[length++] = static_cast<char>(
        std::tolower(static_cast<unsigned char>(value)));
  }
  name[length] = '\0';
}

// Read "colspan=2" (with or without quotes) from a tag; default is 1.
uint8_t tag_colspan(const char *tag) {
  const char *found = std::strstr(tag, "colspan=");
  if (found == nullptr) return 1;
  found += std::strlen("colspan=");
  if (*found == '\'' || *found == '"') ++found;
  if (!is_digit(*found)) return 1;
  const int span = *found - '0';
  return static_cast<uint8_t>(span < 1 ? 1 : (span > 4 ? 4 : span));
}

// Cut an unfinished UTF-8 letter at the end of a shortened text, so the
// screen never gets half a letter.
void trim_broken_utf8(char *text, size_t *length) {
  size_t end = *length;
  size_t tail = 0;
  while (end > 0 && (static_cast<uint8_t>(text[end - 1]) & 0xC0) == 0x80) {
    --end;
    ++tail;
  }
  if (end == 0) return;
  const auto lead = static_cast<uint8_t>(text[end - 1]);
  const size_t expected = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
  if (tail + 1 < expected) *length = end - 1;
  text[*length] = '\0';
}

// Find the last "dd.mm.yyyy" in a text and copy it, or leave it empty.
void last_date(const char *text, char *date) {
  const size_t length = std::strlen(text);
  for (size_t start = 0; start + 10 <= length; ++start) {
    const char *at = text + start;
    bool match = at[2] == '.' && at[5] == '.';
    for (size_t index : {0, 1, 3, 4, 6, 7, 8, 9}) match = match && is_digit(at[index]);
    if (!match) continue;
    std::memcpy(date, at, 10);
    date[10] = '\0';
  }
}

}  // namespace

uint16_t parse_kopecks(const char *text) {
  if (text == nullptr) return 0;
  uint32_t whole = 0;
  size_t digits = 0;
  const char *cursor = text;
  for (; is_digit(*cursor) && digits < 4; ++cursor, ++digits)
    whole = whole * 10 + static_cast<uint32_t>(*cursor - '0');
  if (digits == 0 || (*cursor != ',' && *cursor != '.')) return 0;
  ++cursor;
  if (!is_digit(cursor[0]) || !is_digit(cursor[1]) || cursor[2] != '\0') return 0;
  const uint32_t fraction = static_cast<uint32_t>((cursor[0] - '0') * 10 + (cursor[1] - '0'));
  const uint32_t kopecks = whole * 100 + fraction;
  // Reject impossible values (more than 655 UAH per litre or zero).
  return kopecks == 0 || kopecks > 65535 ? 0 : static_cast<uint16_t>(kopecks);
}

int8_t fuel_column(const char *title) {
  for (size_t index = 0; index < FUEL_COUNT; ++index) {
    if (std::strcmp(title, FUEL_TITLES[index]) == 0)
      return static_cast<int8_t>(index);
  }
  return -1;
}

void FuelTableScanner::feed(const char *data, size_t len) {
  if (data == nullptr || len == 0 || overflow_) return;
  bytes_ += static_cast<uint32_t>(len);
  if (bytes_ > MAX_BODY_BYTES) {
    overflow_ = true;
    return;
  }
  // The rest of the page after the table is not needed.
  for (size_t index = 0; index < len && !table_closed_; ++index)
    process_(data[index]);
}

void FuelTableScanner::process_(char value) {
  if (mode_ == Mode::TAG) {
    tag_char_(value);
  } else if (mode_ == Mode::ENTITY) {
    entity_char_(value);
  } else if (value == '<') {
    mode_ = Mode::TAG;
    tag_len_ = 0;
  } else if (value == '&' && collecting_()) {
    mode_ = Mode::ENTITY;
    entity_len_ = 0;
  } else if (collecting_()) {
    text_char_(value);
  }
}

void FuelTableScanner::tag_char_(char value) {
  if (value != '>') {
    // Long attributes are cut; only the name and colspan are needed.
    if (tag_len_ + 1 < TAG_CAPACITY) tag_[tag_len_++] = value;
    return;
  }
  tag_[tag_len_] = '\0';
  mode_ = Mode::TEXT;
  finish_tag_();
}

void FuelTableScanner::entity_char_(char value) {
  if (value != ';' && entity_len_ + 1 < sizeof(entity_) &&
      (std::isalnum(static_cast<unsigned char>(value)) || value == '#')) {
    entity_[entity_len_++] = value;
    return;
  }
  entity_[entity_len_] = '\0';
  mode_ = Mode::TEXT;
  if (value != ';') {
    // Not a character reference after all: keep the text as it was.
    text_char_('&');
    for (size_t index = 0; index < entity_len_; ++index) text_char_(entity_[index]);
    process_(value);
    return;
  }
  if (std::strcmp(entity_, "amp") == 0) text_char_('&');
  else if (std::strcmp(entity_, "#39") == 0 || std::strcmp(entity_, "apos") == 0) text_char_('\'');
  else if (std::strcmp(entity_, "quot") == 0) text_char_('"');
  else text_char_(' ');  // &nbsp;, dashes and others become a space.
}

void FuelTableScanner::text_char_(char value) {
  if (is_space(value)) {
    pending_space_ = text_len_ > 0;
    return;
  }
  if (pending_space_ && text_len_ + 1 < text_limit_) text_[text_len_++] = ' ';
  pending_space_ = false;
  if (text_len_ + 1 < text_limit_) text_[text_len_++] = value;
}

void FuelTableScanner::finish_tag_() {
  const bool closing = tag_[0] == '/';
  char name[10];
  tag_name(closing ? tag_ + 1 : tag_, name, sizeof(name));
  if (closing) close_tag_(name);
  else open_tag_(name);
}

void FuelTableScanner::open_tag_(const char *name) {
  if (std::strcmp(name, "tr") == 0) {
    in_cell_ = false;
    cell_count_ = 0;
    next_column_ = 0;
  } else if (std::strcmp(name, "td") == 0 || std::strcmp(name, "th") == 0) {
    if (in_cell_) finish_cell_();
    cell_span_ = tag_colspan(tag_);
    start_cell_();
  } else if (std::strcmp(name, "caption") == 0) {
    in_caption_ = true;
    text_len_ = 0;
    pending_space_ = false;
    text_limit_ = CAPTION_CAPACITY;
  } else if (std::strcmp(name, "br") == 0 && collecting_()) {
    pending_space_ = text_len_ > 0;
  }
}

void FuelTableScanner::close_tag_(const char *name) {
  if (std::strcmp(name, "td") == 0 || std::strcmp(name, "th") == 0) {
    if (in_cell_) finish_cell_();
  } else if (std::strcmp(name, "tr") == 0) {
    if (in_cell_) finish_cell_();
    finish_row_();
  } else if (std::strcmp(name, "caption") == 0 && in_caption_) {
    in_caption_ = false;
    read_caption_date_();
  } else if (std::strcmp(name, "table") == 0 && header_seen_) {
    table_closed_ = true;
  }
}

void FuelTableScanner::start_cell_() {
  in_cell_ = true;
  text_len_ = 0;
  pending_space_ = false;
  text_limit_ = FUEL_NAME_CAPACITY;
}

void FuelTableScanner::finish_cell_() {
  in_cell_ = false;
  trim_broken_utf8(text_, &text_len_);
  if (cell_count_ < MAX_COLUMNS) {
    Cell &cell = cells_[cell_count_++];
    cell.column = next_column_;
    std::memcpy(cell.text, text_, text_len_ + 1);
  }
  next_column_ = static_cast<uint8_t>(next_column_ + cell_span_);
}

void FuelTableScanner::finish_row_() {
  if (cell_count_ == 0) return;
  if (!header_seen_) {
    if (std::strcmp(cells_[0].text, OPERATOR_TITLE) == 0) read_header_();
  } else {
    read_prices_();
  }
  cell_count_ = 0;
}

void FuelTableScanner::read_header_() {
  fuel_of_column_.fill(-1);
  size_t fuel_columns = 0;
  for (size_t index = 0; index < cell_count_; ++index) {
    const Cell &cell = cells_[index];
    if (cell.column >= MAX_COLUMNS) continue;
    fuel_of_column_[cell.column] = fuel_column(cell.text);
    if (fuel_of_column_[cell.column] >= 0) ++fuel_columns;
  }
  // Another table may also start with "Оператор"; the price table must
  // have at least one fuel column.
  header_seen_ = fuel_columns > 0;
  if (!header_seen_) return;
  // The caption right above the table carries the date of the prices.
  std::memcpy(table_.date, caption_date_, sizeof(table_.date));
}

void FuelTableScanner::read_prices_() {
  FuelRow row;
  std::memcpy(row.name, cells_[0].text, sizeof(row.name));
  if (row.name[0] == '\0') return;
  bool any_price = false;
  for (size_t index = 1; index < cell_count_; ++index) {
    const Cell &cell = cells_[index];
    const int8_t fuel = cell.column < MAX_COLUMNS ? fuel_of_column_[cell.column] : -1;
    if (fuel < 0) continue;
    row.kopecks[static_cast<size_t>(fuel)] = parse_kopecks(cell.text);
    any_price = any_price || row.kopecks[static_cast<size_t>(fuel)] != 0;
  }
  if (!any_price) return;
  if (table_.count >= FUEL_ROW_CAPACITY) {
    ++table_.dropped;
    return;
  }
  table_.rows[table_.count++] = row;
}

void FuelTableScanner::read_caption_date_() {
  text_[text_len_] = '\0';
  caption_date_[0] = '\0';
  last_date(text_, caption_date_);
}

}  // namespace esphome::usp_fuel
