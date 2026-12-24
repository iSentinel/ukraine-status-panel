#pragma once
// Reads the answers of the two services. No network code here, so the
// rules can be tested on a computer.
//
// OpenRouter: GET https://openrouter.ai/api/v1/key
// DeepSeek:   GET https://api.deepseek.com/user/balance

#include "ai_snapshot.h"

#include <ArduinoJson.h>

#include <cmath>
#include <cstdlib>
#include <cstring>
#include <string>

namespace esphome::usp_ai_direct {

/** Accept a finite number, also when the service sends it as text. */
inline bool read_number(JsonVariantConst value, float *result) {
  if (value.is<const char *>()) {
    const char *text = value.as<const char *>();
    char *end = nullptr;
    const float number = std::strtof(text, &end);
    if (end == text || *end != '\0' || !std::isfinite(number)) return false;
    *result = number;
    return true;
  }
  if (!value.is<float>()) return false;
  *result = value.as<float>();
  return std::isfinite(*result);
}

template<size_t Size>
void copy_text(char (&target)[Size], const char *source) {
  std::strncpy(target, source == nullptr ? "" : source, Size - 1);
  target[Size - 1] = '\0';
}

/** A key without a limit is normal: then only the spending is shown. */
inline bool parse_openrouter(JsonVariantConst root, Snapshot *out) {
  const JsonObjectConst data = root["data"];
  if (data.isNull() || !read_number(data["usage_monthly"], &out->spent))
    return false;
  if (!data["limit"].isNull()) {
    if (!read_number(data["limit"], &out->limit) || out->limit < 0 ||
        !read_number(data["limit_remaining"], &out->remaining))
      return false;
    out->has_limit = true;
  }
  copy_text(out->period, data["limit_reset"].as<const char *>());
  copy_text(out->currency, "USD");
  return true;
}

/** Prefer the dollar balance when the account has several currencies. */
inline bool parse_deepseek(JsonVariantConst root, Snapshot *out) {
  if (!root["is_available"].is<bool>()) return false;
  out->available = root["is_available"].as<bool>();
  bool found = false;
  for (const JsonObjectConst item : root["balance_infos"].as<JsonArrayConst>()) {
    const char *currency = item["currency"];
    float balance = 0;
    if (currency == nullptr || std::strlen(currency) != 3 ||
        !read_number(item["total_balance"], &balance))
      continue;
    const bool dollars = std::strcmp(currency, "USD") == 0;
    if (found && !dollars) continue;
    out->remaining = balance;
    copy_text(out->currency, currency);
    found = true;
    if (dollars) break;
  }
  return found;
}

inline bool parse_answer(Provider provider, const std::string &body,
                         Snapshot *out) {
  JsonDocument document;
  if (deserializeJson(document, body)) return false;
  Snapshot fresh;
  const bool ok = provider == Provider::OPENROUTER
                      ? parse_openrouter(document, &fresh)
                      : parse_deepseek(document, &fresh);
  if (ok) *out = fresh;
  return ok;
}

/** Only plain visible characters may go into the request header. */
inline bool usable_key(const std::string &key) {
  if (key.size() < 8 || key.size() > 128) return false;
  for (const char symbol : key)
    if (symbol <= ' ' || symbol > '~') return false;
  return true;
}

}  // namespace esphome::usp_ai_direct
