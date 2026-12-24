#pragma once
// Limits of one AI service in a form that is ready for the screen.

#include <cstdint>

namespace esphome::usp_ai_direct {

enum class Provider : uint8_t { OPENROUTER = 0, DEEPSEEK = 1 };
constexpr int PROVIDERS = 2;

enum class Status : uint8_t {
  NO_KEY,    // The owner has not entered a key.
  WAITING,   // A key is set, the first answer is not here yet.
  READY,     // The numbers below come from the service.
  BAD_KEY,   // The service refused the key.
  FAILED,    // No usable answer; old numbers are kept if there are any.
};

struct Snapshot {
  Status status{Status::NO_KEY};
  bool has_data{false};
  bool has_limit{false};   // The service gave an upper limit.
  bool available{true};    // DeepSeek: the balance is enough for requests.
  float remaining{0};
  float limit{0};
  float spent{0};          // OpenRouter: spent in this calendar month (UTC).
  char currency[4]{};
  char period[12]{};       // daily, weekly, monthly, or empty.
  uint64_t received_ms{0};
};

}  // namespace esphome::usp_ai_direct
