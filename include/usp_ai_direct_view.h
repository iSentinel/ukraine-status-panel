#pragma once
// Text for the OpenRouter and DeepSeek cards on the AI limits page.
// Shows only what the service answered; without a key the card says so.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

#include "esphome/components/usp_ai_direct/ai_snapshot.h"

namespace usp_ai_direct_view {

using esphome::usp_ai_direct::Provider;
using esphome::usp_ai_direct::Snapshot;
using esphome::usp_ai_direct::Status;

struct Card {
  std::string value;
  std::string status;
  std::string extra;
  std::string note;
  int bar{-1};  // Percent of the limit that is left, or -1 without a limit.
  uint32_t color{0x91A8B2};
};

inline std::string money(float amount, const char *currency) {
  char text[32];
  std::snprintf(text, sizeof(text), "%.2f %s", static_cast<double>(amount),
                currency);
  return text;
}

/** "Оновлено 5 хв тому" */
inline std::string age(uint64_t received_ms, uint64_t now_ms, unsigned lang) {
  static constexpr const char *const FORMAT[] = {
      "Оновлено %u хв тому", "Обновлено %u мин назад", "Updated %u min ago"};
  const uint64_t minutes = now_ms > received_ms ? (now_ms - received_ms) / 60000 : 0;
  char text[64];
  std::snprintf(text, sizeof(text), FORMAT[lang], static_cast<unsigned>(minutes));
  return text;
}

/** What to show while there are no numbers from the service. */
inline Card without_data(Status status, unsigned lang) {
  static constexpr const char *const NO_KEY[] = {"Не налаштовано", "Не настроено", "Not set up"};
  static constexpr const char *const WHERE[] = {
      "Введіть ключ у Web UI панелі", "Введите ключ в Web UI панели",
      "Enter the key in the panel Web UI"};
  static constexpr const char *const WAIT[] = {"Очікуємо відповідь", "Ждём ответ", "Waiting for an answer"};
  static constexpr const char *const REFUSED[] = {"Ключ не прийнято", "Ключ не принят", "Key was refused"};
  static constexpr const char *const FAILED[] = {"Немає відповіді", "Нет ответа", "No answer"};
  Card card;
  card.value = "—";
  if (status == Status::NO_KEY) {
    card.value = NO_KEY[lang];
    card.status = WHERE[lang];
  } else if (status == Status::BAD_KEY) {
    card.status = REFUSED[lang];
    card.color = 0xF87171;
  } else {
    card.status = status == Status::WAITING ? WAIT[lang] : FAILED[lang];
  }
  return card;
}

inline const char *period(const Snapshot &data, unsigned lang) {
  static constexpr const char *const NAMES[4][3] = {
      {"Ліміт на день", "Лимит на день", "Daily limit"},
      {"Ліміт на тиждень", "Лимит на неделю", "Weekly limit"},
      {"Ліміт на місяць", "Лимит на месяц", "Monthly limit"},
      {"Ліміт без скидання", "Лимит без сброса", "Limit without reset"}};
  const char *const codes[] = {"daily", "weekly", "monthly"};
  for (int index = 0; index < 3; ++index)
    if (std::strcmp(data.period, codes[index]) == 0) return NAMES[index][lang];
  return NAMES[3][lang];
}

inline void fill_openrouter(const Snapshot &data, unsigned lang, Card *card) {
  static constexpr const char *const LEFT[] = {"Залишок: ", "Остаток: ", "Left: "};
  static constexpr const char *const OF[] = {" із ", " из ", " of "};
  static constexpr const char *const FREE[] = {"Ліміт ключа не задано", "Лимит ключа не задан", "Key has no limit"};
  static constexpr const char *const SPENT[] = {"За місяць: ", "За месяц: ", "This month: "};
  card->extra = SPENT[lang] + money(data.spent, data.currency);
  if (!data.has_limit) {
    card->value = FREE[lang];
    return;
  }
  char limit[16];
  std::snprintf(limit, sizeof(limit), "%.2f", static_cast<double>(data.limit));
  char left[16];
  std::snprintf(left, sizeof(left), "%.2f", static_cast<double>(data.remaining));
  card->value = std::string(LEFT[lang]) + left + OF[lang] + limit + " " + data.currency;
  card->note = period(data, lang);
  const float share = data.limit > 0 ? data.remaining / data.limit : 0;
  card->bar = std::clamp(static_cast<int>(std::lround(share * 100)), 0, 100);
  card->color = card->bar <= 10 ? 0xF87171 : card->bar <= 25 ? 0xF59E0B : 0x5BD4A4;
}

inline void fill_deepseek(const Snapshot &data, unsigned lang, Card *card) {
  static constexpr const char *const BALANCE[] = {"Баланс: ", "Баланс: ", "Balance: "};
  static constexpr const char *const ENOUGH[] = {"Коштів достатньо", "Средств достаточно", "Enough for requests"};
  static constexpr const char *const EMPTY[] = {"Коштів недостатньо", "Средств недостаточно", "Not enough for requests"};
  card->value = BALANCE[lang] + money(data.remaining, data.currency);
  card->extra = data.available ? ENOUGH[lang] : EMPTY[lang];
  card->color = data.available ? 0x5BD4A4 : 0xF87171;
}

inline Card card(Provider provider, const Snapshot &data, uint64_t now_ms,
                 unsigned language) {
  const unsigned lang = language < 3 ? language : 0;
  if (!data.has_data) return without_data(data.status, lang);
  static constexpr const char *const OLD[] = {"Немає зв'язку · ", "Нет связи · ", "No connection · "};
  Card result;
  if (provider == Provider::OPENROUTER) fill_openrouter(data, lang, &result);
  else fill_deepseek(data, lang, &result);
  result.status = age(data.received_ms, now_ms, lang);
  // Keep the last numbers, but say that they are not fresh.
  if (data.status != Status::READY) {
    result.status = OLD[lang] + result.status;
    result.color = 0x91A8B2;
  }
  return result;
}

/** Codex and Claude subscriptions have no official limit API for devices. */
inline const char *no_official_api(unsigned language) {
  static constexpr const char *const TEXT[] = {
      "Сервіс не віддає ліміти пристроям", "Сервис не отдаёт лимиты устройствам",
      "No official limits API for devices"};
  return TEXT[language < 3 ? language : 0];
}

}  // namespace usp_ai_direct_view
