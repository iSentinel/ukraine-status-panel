#pragma once
// Texts, colours and rules of the "PC" page (readings from AIDA64).
//
// Plain C++: tested on a computer (tests/aida64-native.cpp). The YAML script
// refresh_pc_page puts the results on the screen.

#include <cstdint>
#include <cstdio>
#include <string>

#include "esphome/components/usp_aida64/aida64_session.h"

namespace usp_aida64_view {

using esphome::usp_aida64::Aida64FpsStats;
using esphome::usp_aida64::Aida64Sample;
using esphome::usp_aida64::Problem;

constexpr uint8_t PAGE = 14;       // number of the page in the navigation
constexpr uint8_t HOME = 0;
constexpr uint8_t GRAPH_POINTS = esphome::usp_aida64::Aida64FpsHistory::kCount;

/// Places of the readings in a sample.
enum Place : uint8_t {
  CPU_LOAD, CPU_TEMP, CPU_POWER, RAM_LOAD, DRIVE_TEMP,
  DOWNLOAD, UPLOAD, FPS, GPU_LOAD, GPU_TEMP
};

/// From `warn` a reading is yellow, from `high` it is red.
struct Limits { int warn, high; };

constexpr Limits limits(Place place) {
  return place == CPU_TEMP ? Limits{70, 85}
       : place == GPU_TEMP ? Limits{75, 88}
       : place == DRIVE_TEMP ? Limits{55, 70} : Limits{70, 90};
}

constexpr bool known(const Aida64Sample &sample, Place place) {
  return (sample.valid & (1U << place)) != 0;
}

/// The reading without its fraction, rounded to the nearest number.
constexpr int whole(const Aida64Sample &sample, Place place) {
  const int value = sample.values[place];
  return (value + (value < 0 ? -50 : 50)) / 100;
}

/// Colour of a load or a temperature. An unknown reading is grey.
constexpr uint32_t color(const Aida64Sample &sample, Place place) {
  if (!known(sample, place)) return 0x91A8B2;
  const int value = whole(sample, place);
  return value >= limits(place).high ? 0xF87171
       : value >= limits(place).warn ? 0xFACC15 : 0x5BD4A4;
}

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

/// Whole number with a unit, or a dash when the computer does not send it.
inline std::string text(const Aida64Sample &sample, Place place,
                        const char *unit) {
  if (!known(sample, place)) return "—";
  return std::to_string(whole(sample, place)) + unit;
}

/// Speed of the network: "850 КБ/с" or "12.3 МБ/с".
inline std::string rate(const Aida64Sample &sample, Place place,
                        unsigned language) {
  static const char *const UNIT[2][3] = {{" КБ/с", " КБ/с", " KB/s"},
                                         {" МБ/с", " МБ/с", " MB/s"}};
  if (!known(sample, place)) return "—";
  const int value = whole(sample, place);
  if (value < 1000) return std::to_string(value) + UNIT[0][lang(language)];
  char number[16];
  std::snprintf(number, sizeof(number), "%.1f", value / 1024.0);
  return std::string(number) + UNIT[1][lang(language)];
}

/// Names on the page that depend on the language.
enum class Name : uint8_t { PAGE_NAME, CPU, GPU, MEMORY, OTHER, GAME };

inline const char *name(Name id, unsigned language) {
  static const char *const TEXT[][3] = {
      {"ПК", "ПК", "PC"},
      {"Процесор", "Процессор", "Processor"},
      {"Відеокарта", "Видеокарта", "Graphics card"},
      {"Пам'ять", "Память", "Memory"},
      {"Мережа і диск", "Сеть и диск", "Network and drive"},
      {"Кадри за секунду", "Кадры в секунду", "Frames per second"}};
  return TEXT[static_cast<unsigned>(id)][lang(language)];
}

/// Three lines of the card "Network and drive".
inline std::string network_and_drive(const Aida64Sample &sample,
                                     unsigned language) {
  static const char *const LABEL[3][3] = {
      {"Прийом: ", "Приём: ", "Download: "},
      {"Віддача: ", "Отдача: ", "Upload: "},
      {"Диск: ", "Диск: ", "Drive: "}};
  const unsigned index = lang(language);
  return LABEL[0][index] + rate(sample, DOWNLOAD, language) + "\n" +
         LABEL[1][index] + rate(sample, UPLOAD, language) + "\n" +
         LABEL[2][index] + text(sample, DRIVE_TEMP, " °C");
}

/// Lowest and average number of frames of the last minute.
inline std::string frames(const Aida64FpsStats &stats, unsigned language) {
  static const char *const TEXT[2][3] = {
      {"мін. ", "мин. ", "low "}, {" · сер. ", " · сред. ", " · avg. "}};
  if (!stats.known) return "";
  return TEXT[0][lang(language)] + std::to_string(stats.low) +
         TEXT[1][lang(language)] + std::to_string(stats.mean);
}

/// One point of the graph in pixels from its left upper corner.
struct GraphPoint { int16_t x, y; };

/// Points of the frame rate graph: the newest second is at the right edge.
/// Seconds without a reading are left out. Returns the number of points.
inline size_t graph(const esphome::usp_aida64::Aida64FpsHistory &history,
                    int width, int height, GraphPoint (&points)[GRAPH_POINTS]) {
  int top = 1;
  for (uint8_t i = 0; i < history.count(); ++i)
    if (history.at(i) != history.kMissing && history.at(i) > top)
      top = history.at(i);
  size_t used = 0;
  const int first = GRAPH_POINTS - history.count();
  for (uint8_t i = 0; i < history.count(); ++i) {
    if (history.at(i) == history.kMissing) continue;
    points[used++] = {
        static_cast<int16_t>((first + i) * width / (GRAPH_POINTS - 1)),
        static_cast<int16_t>(height - history.at(i) * height / top)};
  }
  return used;
}

/// One plain line: do readings arrive, and if not, what to do.
inline const char *status(bool enabled, bool has_address, bool fresh,
                          Problem problem, unsigned language) {
  static const char *const TEXT[][3] = {
      {"Увімкніть AIDA64 на вебсторінці панелі",
       "Включите AIDA64 на веб-странице панели",
       "Turn on AIDA64 on the web page of the panel"},
      {"Вкажіть IP-адресу комп'ютера на вебсторінці панелі",
       "Укажите IP-адрес компьютера на веб-странице панели",
       "Enter the IP address of the computer on the web page"},
      {"Дані з AIDA64 надходять", "Данные из AIDA64 поступают",
       "Data from AIDA64 arrives"},
      {"Комп'ютер вимкнений або брандмауер не пускає панель",
       "Компьютер выключен или брандмауэр не пускает панель",
       "The computer is off, or its firewall blocks the panel"},
      {"AIDA64 не надсилає показників: перевірте її профіль",
       "AIDA64 не присылает показаний: проверьте её профиль",
       "AIDA64 sends no readings: check its profile"},
      {"Підключення до комп'ютера…", "Подключение к компьютеру…",
       "Connecting to the computer…"}};
  const unsigned index = !enabled ? 0 : !has_address ? 1 : fresh ? 2
      : problem == Problem::CONNECT || problem == Problem::TIMEOUT ? 3
      : problem == Problem::STALE ? 4 : 5;
  return TEXT[index][lang(language)];
}

/// Opens the page when the computer turns on and leaves it when it is off.
///
/// The owner has the last word: a page that they left does not come back
/// until the computer was silent for a minute, and only a page that opened
/// by itself closes by itself.
class AutoPage {
 public:
  static constexpr uint32_t SILENCE_MS = 60000;
  static constexpr int STAY = -1;

  /// Page to open now, or STAY. Call it about once per second.
  /// `busy`: a window is open or the screen is off, so do not change pages.
  int tick(bool wanted, bool fresh, bool busy, uint8_t page, uint32_t now) {
    if (page != PAGE) this->opened_ = false;
    if (!wanted) {
      this->waiting_ = true;
      return STAY;
    }
    if (!fresh) {
      if (!this->silent_) this->silent_since_ = now;
      this->silent_ = true;
      if (now - this->silent_since_ >= SILENCE_MS) this->waiting_ = true;
      if (!this->opened_ || busy) return STAY;
      this->opened_ = false;
      return HOME;
    }
    this->silent_ = false;
    if (!this->waiting_ || busy) return STAY;
    this->waiting_ = false;
    if (page == PAGE) return STAY;
    this->opened_ = true;
    return PAGE;
  }

 private:
  bool waiting_{true};   // open the page with the next readings
  bool opened_{false};   // the page was opened here, not by the owner
  bool silent_{false};
  uint32_t silent_since_{0};
};

/// The single shared instance used by the YAML script (main loop only).
inline AutoPage &auto_page() {
  static AutoPage instance;
  return instance;
}

}  // namespace usp_aida64_view
