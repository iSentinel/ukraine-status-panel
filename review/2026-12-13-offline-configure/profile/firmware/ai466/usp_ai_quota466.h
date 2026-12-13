#pragma once

#include <cmath>
#include <cstdint>
#include <cstdio>

namespace usp_ai_quota466 {
constexpr int PROVIDERS = 4;
constexpr int WINDOWS = 2;
constexpr int TTL = 900;
enum class Quality { MISSING, CLOCK, LIVE, STALE, RESET_PENDING };

struct Window {
  float remaining = 0;
  int32_t observed = 0;
  int32_t reset = 0;
  int32_t duration = 0;
};

// The signed native API integers are intentionally bounded to Unix seconds.
// Each slot must be assigned to one account/pool by the trusted exporter.
class Store {
 public:
  bool update(int provider, int slot, float remaining, int32_t observed,
              int32_t reset, int32_t duration, int64_t now) {
    if (provider < 0 || provider >= PROVIDERS || slot < 0 || slot >= WINDOWS ||
        !std::isfinite(remaining) || remaining < 0 || remaining > 100 ||
        now <= 0 || observed <= 0 || observed > now + 30 ||
        now - observed > TTL || duration <= 0 || duration > 527040 ||
        reset < 0 || (reset && (reset < observed ||
            int64_t(reset) - observed > int64_t(duration) * 60 + 300)))
      return false;
    auto &item = data_[provider][slot];
    if (observed <= item.observed) return false;
    item = {remaining, observed, reset, duration};
    return true;
  }

  const Window &get(int provider, int slot) const { return data_[provider][slot]; }

 private:
  Window data_[PROVIDERS][WINDOWS]{};
};

inline Quality quality(const Window &w, int64_t now) {
  if (w.observed == 0) return Quality::MISSING;
  if (now <= 0 || now < int64_t(w.observed) - 30) return Quality::CLOCK;
  if (w.reset && now >= w.reset) return Quality::RESET_PENDING;
  if (now - w.observed > TTL) return Quality::STALE;
  return Quality::LIVE;
}

inline Store &store() {
  static Store state;
  return state;
}

struct View {
  char value[80]{};
  char status[128]{};
  int bar = -1;
  uint32_t color = 0x91A8B2;
};

inline View view(const Window &w, int64_t now, unsigned lang) {
  lang = lang < 3 ? lang : 0;
  const char *missing[] = {"Немає даних", "Нет данных", "No data"};
  const char *clock[] = {"Чекаємо час", "Ожидаем время", "Waiting for time"};
  const char *stale[] = {"Застаріло", "Устарело", "Stale"};
  const char *pending[] = {"Чекаємо оновлення", "Ждём обновления", "Awaiting update"};
  const char *left[] = {"Залишок", "Остаток", "Remaining"};
  const char *reset[] = {"Скидання", "Сброс", "Reset"};
  const char *unknown[] = {"Час невідомий", "Время неизвестно", "Reset unknown"};
  const char *age[] = {"Вік", "Возраст", "Age"};
  const char *mins[] = {"хв", "мин", "min"};
  View result;
  const auto q = quality(w, now);
  if (q == Quality::MISSING || q == Quality::CLOCK) {
    std::snprintf(result.value, sizeof(result.value), "%s", "—");
    std::snprintf(result.status, sizeof(result.status), "%s",
                  q == Quality::MISSING ? missing[lang] : clock[lang]);
    return result;
  }
  std::snprintf(result.value, sizeof(result.value), "%s: %.1f%% · %d %s",
                left[lang], double(w.remaining), int(w.duration), mins[lang]);
  const auto age_min = static_cast<long long>(now > w.observed ?
                    (now - w.observed) / 60 : 0);
  if (q != Quality::LIVE) {
    std::snprintf(result.status, sizeof(result.status), "%s · %s %lld %s",
                  q == Quality::STALE ? stale[lang] : pending[lang],
                  age[lang], age_min, mins[lang]);
    return result;
  }
  result.bar = static_cast<int>(std::lround(w.remaining));
  result.color = w.remaining <= 10 ? 0xF87171 :
                 w.remaining <= 25 ? 0xF59E0B : 0x5BD4A4;
  if (w.reset) {
    const auto minutes = static_cast<long long>((w.reset - now + 59) / 60);
    std::snprintf(result.status, sizeof(result.status), "%s: %lld:%02lld · %s %lld %s",
                  reset[lang], minutes / 60, minutes % 60,
                  age[lang], age_min, mins[lang]);
  } else {
    std::snprintf(result.status, sizeof(result.status), "%s · %s %lld %s",
                  unknown[lang], age[lang], age_min, mins[lang]);
  }
  return result;
}
}  // namespace usp_ai_quota466
