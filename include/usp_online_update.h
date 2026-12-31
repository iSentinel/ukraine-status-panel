#pragma once
// Firmware updates from GitHub for the public build: rules and screen texts.
//
// How it works: the panel reads a small list (manifest.json) with the newest
// version. There are two lists: "stable" for everybody and "beta" for owners
// who want new versions earlier. The panel never installs anything itself:
// the owner presses the button on the screen.
//
// Row order of texts: 0 = Ukrainian, 1 = Russian, 2 = English (ui_language).
// Plain C++: tested on a computer (tests/online-update-native.cpp).

#include <cstdint>
#include <string>

#if __has_include("version_policy.h")
#include "version_policy.h"  // The firmware build copies it next to this file.
#else
#include "../components/usp_ota_guard/version_policy.h"  // Desktop tests.
#endif

namespace usp_online_update {

constexpr const char *SITE =
    "https://isentinel.github.io/ukraine-status-panel/firmware/";
constexpr const char *PRODUCT = "Ukraine Status Panel";
constexpr uint32_t CHECK_TIMEOUT_MS = 60000;

enum class Channel : uint8_t { STABLE = 0, BETA = 1 };
enum class Status : uint8_t {
  WAITING, CHECKING, CURRENT, AVAILABLE, INSTALLING, CHECK_FAILED, INSTALL_FAILED
};

/// Saved choice of the owner. A negative number means "not chosen yet": then
/// a beta version stays with the beta list and a release with the stable one.
inline Channel channel(int saved, const std::string &current) {
  if (saved == 0) return Channel::STABLE;
  if (saved > 0) return Channel::BETA;
  return current.find('-') == std::string::npos ? Channel::STABLE : Channel::BETA;
}

/// Folder of one list. The firmware file must be in the same folder.
inline std::string folder(Channel value) {
  return std::string(SITE) + (value == Channel::BETA ? "beta/" : "stable/");
}
inline std::string manifest_url(Channel value) {
  return folder(value) + "manifest.json";
}

/// True when the found file comes from the list that is selected now.
inline bool from_channel(const std::string &firmware_url, Channel value) {
  return firmware_url.rfind(folder(value), 0) == 0;
}

/// Offer only this product and only a newer version, never an older one.
inline bool offered(const std::string &product, const std::string &found,
                    const std::string &current) {
  return product == PRODUCT && found != current &&
         esphome::usp_ota_version::allowed(found, current, false);
}

/// What happens now. Filled by the YAML scripts, read by the update window.
struct State {
  bool requested{false};   // the owner or the timer has asked for a check
  bool answered{false};    // the last check has brought a valid list
  bool installing{false};
  bool install_failed{false};
  uint32_t asked_ms{0};
  std::string announced;   // version already shown in the news window
};

inline State &state() {
  static State value;
  return value;
}

/// Decide what the window shows. `error` is the error mark of the checker.
inline Status status(const State &now, bool error, bool offer, uint32_t ms) {
  if (now.install_failed) return Status::INSTALL_FAILED;
  if (now.installing) return error ? Status::INSTALL_FAILED : Status::INSTALLING;
  if (error) return Status::CHECK_FAILED;
  if (now.requested)
    return ms - now.asked_ms > CHECK_TIMEOUT_MS ? Status::CHECK_FAILED
                                                : Status::CHECKING;
  if (!now.answered) return Status::WAITING;
  return offer ? Status::AVAILABLE : Status::CURRENT;
}

constexpr unsigned lang(unsigned language) { return language < 2 ? language : 2; }

enum class Label : uint8_t {
  TITLE, INSTALLED, STABLE, BETA, CHECK, INSTALL, CLOSE, BETA_NOTE, FOUND, WHERE,
  COUNT
};

inline const char *label(Label id, unsigned language) {
  static const char *const TEXT[3][static_cast<unsigned>(Label::COUNT)] = {
      {"Оновлення панелі", "Встановлено: ", "Стабільні", "Бета",
       "Перевірити", "Оновити", "Закрити",
       "Бета-версії виходять раніше, але можуть мати помилки.",
       "Є нова версія ", "Налаштування - Система - Оновлення"},
      {"Обновление панели", "Установлено: ", "Стабильные", "Бета",
       "Проверить", "Обновить", "Закрыть",
       "Бета-версии выходят раньше, но в них могут быть ошибки.",
       "Есть новая версия ", "Настройки - Система - Обновление"},
      {"Panel update", "Installed: ", "Stable", "Beta", "Check", "Update",
       "Close", "Beta versions come earlier but may have faults.",
       "New version ", "Settings - System - Update"}};
  return TEXT[lang(language)][static_cast<unsigned>(id)];
}

/// Main line of the update window.
inline std::string status_text(Status value, const std::string &found,
                               unsigned language) {
  static const char *const TEXT[3][7] = {
      {"Ще не перевірено", "Перевіряємо...", "Встановлено останню версію",
       "Є нова версія ",
       "Завантажуємо. Екран може завмерти на кілька хвилин.\n"
       "Не вимикайте живлення: панель перезапуститься сама.",
       "Не вдалося перевірити. Перевірте Wi-Fi і спробуйте пізніше.",
       "Не вдалося оновити. Працює попередня версія."},
      {"Ещё не проверено", "Проверяем...", "Установлена последняя версия",
       "Есть новая версия ",
       "Загружаем. Экран может замереть на несколько минут.\n"
       "Не выключайте питание: панель перезапустится сама.",
       "Не удалось проверить. Проверьте Wi-Fi и попробуйте позже.",
       "Не удалось обновить. Работает прежняя версия."},
      {"Not checked yet", "Checking...", "The latest version is installed",
       "New version ",
       "Downloading. The screen may freeze for a few minutes.\n"
       "Keep the power on: the panel restarts by itself.",
       "Could not check. Check the Wi-Fi and try again later.",
       "The update failed. The previous version is still running."}};
  const std::string text = TEXT[lang(language)][static_cast<unsigned>(value)];
  return value == Status::AVAILABLE ? text + found : text;
}

}  // namespace usp_online_update
