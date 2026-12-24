#pragma once

#include <cstdint>

namespace usp_dma_guard {

/** Host-only DMA ownership model; never release on an unconfirmed callback. */
class TransferGuard {
 public:
  enum class Phase : uint8_t {
    IDLE, SUBMITTING, IN_FLIGHT, QUARANTINED, FAULTED
  };

  uint32_t begin() {
    if (phase_ != Phase::IDLE) return 0;
    if (++generation_ == 0) ++generation_;
    active_ = generation_;
    early_completed_ = false;
    phase_ = Phase::SUBMITTING;
    return active_;
  }

  bool submission_result(uint32_t id, bool accepted) {
    if (phase_ != Phase::SUBMITTING || id == 0 || id != active_)
      return false;
    if (!accepted && early_completed_) {
      phase_ = Phase::FAULTED;  // Contradictory driver result: never reuse.
      ++faults_;
      return false;
    }
    if (!accepted || early_completed_) {
      phase_ = Phase::IDLE;
      active_ = 0;
      if (early_completed_) ++completions_;
      early_completed_ = false;
      return true;
    }
    phase_ = Phase::IN_FLIGHT;
    return true;
  }

  bool wait_timeout(uint32_t id) {
    if (phase_ != Phase::IN_FLIGHT || id == 0 || id != active_)
      return false;
    phase_ = Phase::QUARANTINED;
    ++timeouts_;
    return true;
  }

  bool complete(uint32_t id) {
    if (id == 0 || id != active_) return false;
    if (phase_ == Phase::SUBMITTING) {
      if (early_completed_) return false;
      early_completed_ = true;
      return true;  // Hold until driver confirms request acceptance.
    }
    if (phase_ != Phase::IN_FLIGHT && phase_ != Phase::QUARANTINED)
      return false;
    phase_ = Phase::IDLE;
    active_ = 0;
    ++completions_;
    return true;
  }

  bool request_reset() const { return phase_ == Phase::IDLE; }
  bool can_reuse() const { return phase_ == Phase::IDLE; }
  bool early_completion_pending() const { return early_completed_; }
  Phase phase() const { return phase_; }
  uint32_t active_id() const { return active_; }
  uint32_t timeouts() const { return timeouts_; }
  uint32_t completions() const { return completions_; }
  uint32_t faults() const { return faults_; }

 private:
  Phase phase_{Phase::IDLE};
  uint32_t generation_{0};
  uint32_t active_{0};
  uint32_t timeouts_{0};
  uint32_t completions_{0};
  uint32_t faults_{0};
  bool early_completed_{false};
};
}  // namespace usp_dma_guard
