#include "weather-fixture.h"
#include "usp_provider_time.h"

static constexpr int64_t MINUTE = 60;
static constexpr int64_t WINDOW = 45 * MINUTE;

static void publish(TestWeather &client, const char *local, bool offset = true) {
  auto data = valid_payload();
  data["current"]["time"] = local;
  data["timezone"] = "Europe/Kyiv";
  if (offset) data["utc_offset_seconds"] = 7200;
  assert(client.apply(serialized(data)));
  assert(client.weather_valid());
}

static void freshness_and_repeated_reply(uint32_t epoch) {
  TestWeather client;
  esphome::time::RealTimeClock clock;
  client.set_time_source(&clock);
  clock.current.timestamp = epoch + WINDOW;
  publish(client, "2026-11-17T12:00");
  assert(!client.weather_stale());
  ++clock.current.timestamp;
  assert(client.weather_stale());
  ++esphome::test_millis;
  publish(client, "2026-11-17T12:00");
  assert(client.weather_stale() && client.current_snapshot().stale_latched);
  publish(client, "2026-11-17T12:15");
  assert(!client.weather_stale());
  publish(client, "2026-11-17T12:05");
  assert(client.current_snapshot().updated_time == "2026-11-17T12:15");
  assert(!client.last_fetch_ok());
}

static void clock_and_offset(uint32_t epoch) {
  TestWeather client;
  esphome::time::RealTimeClock clock;
  client.set_time_source(&clock);
  clock.current.timestamp = epoch - 121;
  publish(client, "2026-11-17T12:00");
  assert(client.weather_stale());
  clock.current.timestamp = epoch - 120;
  assert(!client.weather_stale());
  clock.current.valid = false;
  assert(client.weather_stale());
  clock.current.valid = true;
  clock.current.timestamp = epoch;
  assert(!client.weather_stale());
  publish(client, "2026-11-17T12:00", false);
  assert(client.weather_stale());
}

static void monotonic_receipt(uint32_t epoch) {
  TestWeather client;
  esphome::time::RealTimeClock clock;
  client.set_time_source(&clock);
  clock.current.timestamp = epoch;
  esphome::test_millis = UINT32_MAX - 10;
  publish(client, "2026-11-17T12:00");
  esphome::test_millis += 20;
  assert(!client.weather_stale());
  esphome::test_millis += WINDOW * 1000;
  assert(client.weather_stale());
  esphome::test_millis = UINT32_MAX - 10;
  assert(client.weather_stale());
}

int main() {
  const auto epoch = usp_provider_time::utc_epoch("2026-11-17T12:00", 7200, true);
  assert(epoch && *epoch == 1794909600);
  freshness_and_repeated_reply(*epoch);
  clock_and_offset(*epoch);
  monotonic_receipt(*epoch);
  std::cout << "WEATHER_OBSERVATION_FRESHNESS=PASS actual_candidate\n";
}
