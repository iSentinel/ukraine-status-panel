#pragma once

#include "alarm_schedule.h"
#include "nvs.h"

#include <cstddef>
#include <cstring>

namespace esphome::usp_alarm {

/** A dedicated NVS namespace keeps alarm durability independent of global sync. */
class AlarmNvsStore {
 public:
  enum class Result : uint8_t { VERIFIED, NOT_SAVED, UNCONFIRMED };
  enum class ReadStatus : uint8_t { LOADED, MISSING, INVALID_RECORD, UNAVAILABLE };

  /** Distinguish fresh installs from failures reading existing alarm data. */
  static ReadStatus read(::usp_alarm_schedule::Store *value) {
    if (value == nullptr) return ReadStatus::UNAVAILABLE;
    nvs_handle_t handle{};
    const esp_err_t opened = nvs_open("usp_alarm", NVS_READONLY, &handle);
    if (opened == ESP_ERR_NVS_NOT_FOUND) return ReadStatus::MISSING;
    if (opened != ESP_OK) return ReadStatus::UNAVAILABLE;
    size_t size = sizeof(*value);
    const auto status = nvs_get_blob(handle, "schedule_v1", value, &size);
    nvs_close(handle);
    if (status == ESP_ERR_NVS_NOT_FOUND) return ReadStatus::MISSING;
    if (status == ESP_ERR_NVS_INVALID_LENGTH ||
        (status == ESP_OK && size != sizeof(*value))) return ReadStatus::INVALID_RECORD;
    return status == ESP_OK ? ReadStatus::LOADED : ReadStatus::UNAVAILABLE;
  }

  static bool load(::usp_alarm_schedule::Store *value) {
    return read(value) == ReadStatus::LOADED;
  }

  /** A failure in another component's preferences queue cannot mask this key. */
  static Result save(const ::usp_alarm_schedule::Store &value) {
    nvs_handle_t handle{};
    if (nvs_open("usp_alarm", NVS_READWRITE, &handle) != ESP_OK)
      return Result::UNCONFIRMED;
    const auto written = nvs_set_blob(handle, "schedule_v1", &value, sizeof(value));
    const auto committed = written == ESP_OK ? nvs_commit(handle) : written;
    nvs_close(handle);
    if (committed != ESP_OK && written == ESP_OK)
      return Result::UNCONFIRMED;
    ::usp_alarm_schedule::Store confirmed{};
    if (!load(&confirmed)) return Result::UNCONFIRMED;
    return std::memcmp(&value, &confirmed, sizeof(value)) == 0
               ? Result::VERIFIED : Result::NOT_SAVED;
  }
};

}  // namespace esphome::usp_alarm
