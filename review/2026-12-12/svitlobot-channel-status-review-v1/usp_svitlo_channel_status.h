#pragma once
#define ARDUINOJSON_ENABLE_STD_STRING 1
#include <ArduinoJson.h>
#include <algorithm>
#include <string_view>
#include <vector>
namespace usp_svitlo_status {
struct JsonKeyScope {
  char opening;
  std::vector<std::string_view> keys;
};

inline bool unique_json_keys(std::string_view body) {
  std::vector<JsonKeyScope> scopes;
  for (std::size_t index = 0; index < body.size();) {
    const char character = body[index];
    if (character == '{' || character == '[') {
      if (scopes.size() >= 16) return false;
      scopes.push_back({character, {}});
      ++index;
      continue;
    }
    if (character == '}' || character == ']') {
      if (scopes.empty() || scopes.back().opening !=
          (character == '}' ? '{' : '[')) return false;
      scopes.pop_back();
      ++index;
      continue;
    }
    if (character != '"') { ++index; continue; }
    const std::size_t start = ++index;
    bool escaped = false;
    for (; index < body.size(); ++index) {
      if (escaped) { escaped = false; continue; }
      if (body[index] == '\\') { escaped = true; continue; }
      if (body[index] == '"') break;
    }
    if (index == body.size()) return false;
    const auto name = body.substr(start, index++ - start);
    std::size_t next = index;
    while (next < body.size() &&
           (body[next] == ' ' || body[next] == '\t' ||
            body[next] == '\r' || body[next] == '\n')) ++next;
    if (next < body.size() && body[next] == ':') {
      if (scopes.empty() || scopes.back().opening != '{' ||
          name.find('\\') != std::string_view::npos) return false;
      auto &keys = scopes.back().keys;
      if (std::find(keys.begin(), keys.end(), name) != keys.end())
        return false;
      keys.push_back(name);
    }
  }
  return scopes.empty();
}


enum class Channel : uint8_t { Unknown, Waiting, On, Off, Paused, Recovering };
// Diagnostics only: no inference about completion of a queued operation.
inline Channel decode(std::string_view body) {
  if (body.empty() || body.size()>2048 || !unique_json_keys(body))
    return Channel::Unknown;
  JsonDocument doc;
  if (deserializeJson(doc,body.data(),body.size()) ||
      !doc.is<JsonObject>() || !doc["status"].is<JsonObject>())
    return Channel::Unknown;
  auto id=doc["status"]["id"];
  if (!id.is<int>()) return Channel::Unknown;
  switch(id.as<int>()) {
    case 0: return Channel::Waiting;
    case 1: return Channel::On;
    case 2: return Channel::Off;
    case 3: return Channel::Paused;
    case 4: return Channel::Recovering;
    default: return Channel::Unknown;
  }
}
} // namespace usp_svitlo_status
