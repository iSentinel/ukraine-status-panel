#pragma once
/** Try new network settings without losing the panel when they are wrong. */

#include <cstdint>

#ifdef USE_ESP32
#include "esp_netif.h"
#include "esp_netif_net_stack.h"
#include "lwip/etharp.h"
#include "esphome/components/wifi/wifi_component.h"
#include "esphome/core/helpers.h"
#endif

namespace usp_network_trial {

/** Pause between two questions to the router. */
constexpr uint32_t ASK_EVERY_MS = 3000;

/** After "Apply" the answer is needed soon. After a restart the router may
 * still be starting itself, so the panel waits two minutes for it. */
constexpr int tries(bool applied_by_owner) { return applied_by_owner ? 5 : 40; }

/** The panel and the router must be different devices of one subnet.
 * The byte order does not matter as long as it is the same everywhere. */
constexpr bool plausible(uint32_t ip, uint32_t gateway, uint32_t mask) {
  return ip != 0 && gateway != 0 && mask != 0 && ip != gateway &&
         (ip & mask) == (gateway & mask);
}

#ifdef USE_ESP32
/** Wi-Fi settings before and during the trial; kept in memory only. */
struct Trial {
  esphome::wifi::WiFiAP before{};
  esphome::wifi::WiFiAP next{};
  void clear() { *this = Trial{}; }
};

inline Trial &trial() {
  static Trial value;
  return value;
}

/** Forget old answers, so that only a fresh one counts. */
inline void forget_neighbours(esp_netif_t *interface) {
  auto *net = static_cast<struct netif *>(esp_netif_get_netif_impl(interface));
  if (net == nullptr) return;
  esphome::LwIPLock lock;
  etharp_cleanup_netif(net);
}

/** Has the router answered? If not, ask it again. */
inline bool gateway_answers(esp_netif_t *interface) {
  esp_netif_ip_info_t info{};
  auto *net = static_cast<struct netif *>(esp_netif_get_netif_impl(interface));
  if (net == nullptr || esp_netif_get_ip_info(interface, &info) != ESP_OK) return false;
  ip4_addr_t gateway{};
  gateway.addr = info.gw.addr;
  struct eth_addr *hardware = nullptr;
  const ip4_addr_t *found = nullptr;
  esphome::LwIPLock lock;
  if (etharp_find_addr(net, &gateway, &hardware, &found) >= 0) return true;
  etharp_request(net, &gateway);
  return false;
}
#endif

}  // namespace usp_network_trial
