#include "shelly_em_client.h"
#include "esp_http_client.h"
#include <cassert>
#include <iostream>
using esphome::usp_shelly_em::ShellyEmClient;
class Client : public ShellyEmClient {
 public:
  void refresh() { perform_refresh_(true); }
};
void changed_during_request(int kind) {
  Client client;
  client.set_host("device-a");
  client.set_enabled(true);
  client.refresh();
  assert(client.snapshot().complete);
  requested_urls.clear();
  request_hook = [&] {
    if (kind == 0) client.set_host("device-b");
    if (kind == 1) client.set_port(8080);
    if (kind == 2) client.set_password("test-value");
    if (kind == 3) client.set_enabled(false);
    assert(client.snapshot().sequence == 0);
    assert(!client.channel(0).valid);
  };
  client.refresh();
  assert(requested_urls.size() == 2);
  assert(requested_urls[0] == "http://device-a:80/rpc/EM1.GetStatus?id=0");
  assert(requested_urls[1] == "http://device-a:80/rpc/EM1.GetStatus?id=1");
  assert(!client.snapshot().complete);
  assert(client.snapshot().sequence == 0);
  client.set_enabled(true);
  requested_urls.clear();
  client.refresh();
  assert(client.snapshot().complete);
  assert(client.snapshot().sequence == 1);
  if (kind == 0) assert(requested_urls[0].find("device-b:80") != std::string::npos);
  if (kind == 1) assert(requested_urls[0].find("device-a:8080") != std::string::npos);
}
int main() {
  for (int kind = 0; kind != 4; ++kind) changed_during_request(kind);
  Client client;
  client.set_host("device-a");
  client.set_enabled(true);
  client.refresh();
  client.set_host("device-a");
  client.set_port(0);
  client.set_password("");
  client.set_enabled(true);
  assert(client.snapshot().complete);
  assert(client.snapshot().sequence == 1);
  std::cout << "SHELLY_CONFIG_GENERATION=PASS changes4 idempotent1 actual_client\n";
}
