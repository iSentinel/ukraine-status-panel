#pragma once
// Diagnostic admission at the LVGL owner-task loop boundary only.
// This is not proof of electrical scanout idle.
#include <cstdint>

namespace usp_memory_admission {
enum class Reason : uint8_t {
  Ready, Paused, Unsupported, MissingFrame, IncompleteFrame,
  FailedDisplay, InvalidOwner, ActiveRender, SubmitFailed
};

struct Snapshot {
  bool owner{};
  bool paused{};
  bool exact_native_single_display{};
  bool failed_display{};
  bool handler_returned{};
  bool frame_presented{};
  bool frame_complete{};
  bool submit_ok{};
};

constexpr Reason evaluate(const Snapshot &s) {
  if (!s.owner) return Reason::InvalidOwner;
  if (s.paused) return Reason::Paused;
  if (!s.exact_native_single_display) return Reason::Unsupported;
  if (s.failed_display) return Reason::FailedDisplay;
  if (!s.handler_returned) return Reason::ActiveRender;
  if (!s.submit_ok) return Reason::SubmitFailed;
  if (!s.frame_presented) return Reason::MissingFrame;
  if (!s.frame_complete) return Reason::IncompleteFrame;
  return Reason::Ready;
}
}  // namespace usp_memory_admission
