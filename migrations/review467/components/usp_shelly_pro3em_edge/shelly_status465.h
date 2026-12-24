#pragma once

#include <cstdint>
#include <cstdio>
#include <string>

namespace usp_shelly_status465 {

enum class Reason : uint8_t {
  Waiting, Disabled, Unconfigured, NoNetwork, NoResponse, Auth, HttpError,
  Identity, Incomplete, Stale, Ready
};

constexpr uint64_t never = UINT64_MAX;

/** Only a reading with at least one usable phase starts a new observation time. */
inline uint64_t last_success(bool complete, uint64_t previous, uint64_t now) {
  return complete ? now : previous;
}

/** Classify the last attempted RPC without guessing from earlier measurements. */
inline Reason failure(bool online, int code, bool verified) {
  if (!online) return Reason::NoNetwork;
  if (code == 401 || code == 403) return Reason::Auth;
  if (code <= 0) return Reason::NoResponse;
  if (code != 200) return Reason::HttpError;
  return verified ? Reason::Incomplete : Reason::Identity;
}

/** Network loss or an expired sample makes all displayed phase values unknown. */
inline Reason current(Reason reason, uint64_t seen, uint64_t now, bool online) {
  if (reason != Reason::Ready) return reason;
  if (!online) return Reason::NoNetwork;
  if (seen == never || now < seen || now - seen > 20000) return Reason::Stale;
  return Reason::Ready;
}

inline const char *caption(Reason reason, unsigned lang) {
  static constexpr const char *labels[][3] = {
      {"Очікування", "Ожидание", "Waiting"},
      {"Shelly вимкнено", "Shelly выключен", "Shelly disabled"},
      {"Немає адреси", "Нет адреса", "Address missing"},
      {"Немає мережі", "Нет сети", "Network offline"},
      {"Немає відповіді", "Нет ответа", "No response"},
      {"Потрібен доступ", "Требуется доступ", "Access required"},
      {"Помилка HTTP", "Ошибка HTTP", "HTTP error"},
      {"Модель не звірено", "Модель не сверена", "Model unverified"},
      {"Неповні дані", "Неполные данные", "Incomplete data"},
      {"Дані застаріли", "Данные устарели", "Data stale"},
      {"Актуально", "Актуально", "Live"}};
  return labels[static_cast<unsigned>(reason)][lang < 3 ? lang : 2];
}

/** The last confirmed sample remains identifiable during an outage. */
inline std::string age(uint64_t seen, uint64_t now, unsigned lang) {
  if (seen == never || now < seen)
    return lang == 0 ? "Ще немає вимірювань" : lang == 1 ? "Измерений ещё нет" : "No reading yet";
  const uint64_t seconds = (now - seen) / 1000;
  const char *prefix = lang == 0 ? "Останній вимір" : lang == 1 ? "Последний замер" : "Last reading";
  const char *unit = seconds < 60 ? (lang < 2 ? "с" : "s")
      : seconds < 3600 ? (lang == 0 ? "хв" : lang == 1 ? "мин" : "min")
      : (lang == 0 ? "год" : lang == 1 ? "ч" : "h");
  const uint64_t value = seconds < 60 ? seconds : seconds < 3600 ? seconds / 60 : seconds / 3600;
  char text[96];
  std::snprintf(text, sizeof(text), "%s · %llu %s", prefix,
                static_cast<unsigned long long>(value), unit);
  return text;
}
}  // namespace usp_shelly_status465
