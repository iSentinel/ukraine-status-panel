#pragma once
// Requests to siren.pp.ua (all regions) and Kyiv Digital (the city of Kyiv).
#include "alert_sources.h"
#include "neptun_alert_parser.h"

#include "esp_http_client.h"

#include <cstdint>
#include <string>

namespace esphome::usp_neptun {

/// Runs on the NEPTUN worker task only, so it needs no lock of its own.
class OfficialAlertsClient {
 public:
  ~OfficialAlertsClient() { this->close(); }

  /// Alerts of all regions. `result` changes only when the end is OK.
  FetchEnd fetch_regions(AlertScanResult *result);
  /// Level of the city of Kyiv: 0 none, 1 yellow, 2 red.
  FetchEnd fetch_kyiv(int *level);
  void close();

 private:
  bool open_(esp_http_client_handle_t *client, const char *url);
  bool read_regions_(const uint8_t *data, size_t size, bool gzip,
                     AlertScanResult *result);

  esp_http_client_handle_t regions_client_{nullptr};
  esp_http_client_handle_t kyiv_client_{nullptr};
  // The last list and its mark. "Not changed" (304) means: use it again.
  std::string etag_;
  AlertScanResult last_{};
  uint32_t last_full_ms_{0};
};

}  // namespace esphome::usp_neptun
