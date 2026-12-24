#pragma once

#include <cstdint>

// Independent, wrap-safe freshness rule used by the future 3-phase client.
namespace esphome::usp_shelly_pro3em_edge {

inline bool sample_is_fresh(uint32_t now_ms, uint32_t sample_ms,
                            uint32_t limit_ms, bool network_online) {
  return network_online && limit_ms > 0 &&
         static_cast<uint32_t>(now_ms - sample_ms) <= limit_ms;
}


// One notification per health-state edge, plus normal RPC updates.
inline bool should_notify_ui(bool pending, bool previous_fresh,
                             bool current_fresh) {
  return pending || previous_fresh != current_fresh;
}

}  // namespace esphome::usp_shelly_pro3em_edge
