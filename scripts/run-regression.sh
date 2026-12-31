#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PINNED_ESPHOME_BIN="/opt/esphome-2026.10.2/bin/esphome"
EXPECTED_ESPHOME_VERSION="2026.10.2"

usage() {
  cat <<EOF
Usage: $0 [--check-toolchain|--check-lvgl-root]

Run the project regression suite with the pinned ESPHome toolchain.

Options:
  --check-toolchain  Validate ESPHome selection/version and exit.
  --check-lvgl-root  Validate the pinned LVGL 9.5 source and exit.
  -h, --help         Show this help and exit.
EOF
}

case "${1:-}" in
  "") ;;
  --check-toolchain) CHECK_TOOLCHAIN=1 ;;
  --check-lvgl-root) CHECK_LVGL_ROOT=1 ;;
  -h|--help) usage; exit 0 ;;
  *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
esac
if (( $# > 1 )); then
  echo "Too many arguments." >&2
  usage >&2
  exit 2
fi

if [[ -z "${ESPHOME_BIN:-}" ]]; then
  if [[ -x "$PINNED_ESPHOME_BIN" ]]; then
    ESPHOME_BIN="$PINNED_ESPHOME_BIN"
  else
    ESPHOME_BIN="$(command -v esphome || true)"
  fi
fi
if [[ -z "$ESPHOME_BIN" || ! -x "$ESPHOME_BIN" ]]; then
  echo "ERROR: ESPHome executable not found: ${ESPHOME_BIN:-unset}" >&2
  exit 127
fi
actual_esphome_version="$("$ESPHOME_BIN" version | awk '{print $2}')"
if [[ "$actual_esphome_version" != "$EXPECTED_ESPHOME_VERSION" ]]; then
  echo "ERROR: ESPHome version mismatch: expected $EXPECTED_ESPHOME_VERSION, got $actual_esphome_version" >&2
  exit 78
fi
export ESPHOME_BIN
if [[ "${CHECK_TOOLCHAIN:-0}" == "1" ]]; then
  printf 'REGRESSION_TOOLCHAIN=PASS esphome=%s version=%s\n' \
    "$ESPHOME_BIN" "$actual_esphome_version"
  exit 0
fi



validate_lvgl_version() {
  local header="$USP_LVGL_ROOT/lv_version.h"
  if [[ ! -f "$header" ]]; then
    echo "ERROR: USP_LVGL_ROOT requires exactly LVGL 9.5.0: missing version header" >&2
    return 78
  fi
  local symbol expected matches
  for symbol in MAJOR MINOR PATCH; do
    case "$symbol" in
      MAJOR) expected=9 ;;
      MINOR) expected=5 ;;
      PATCH) expected=0 ;;
    esac
    matches=$(grep -Ec "^[[:space:]]*#[[:space:]]*define[[:space:]]+LVGL_VERSION_${symbol}[[:space:]]+" "$header" || true)
    if [[ "$matches" != 1 ]] || ! grep -Eq "^[[:space:]]*#[[:space:]]*define[[:space:]]+LVGL_VERSION_${symbol}[[:space:]]+${expected}([[:space:]]|$)" "$header"; then
      echo "ERROR: USP_LVGL_ROOT requires exactly LVGL 9.5.0: $header" >&2
      return 78
    fi
  done
}


resolve_lvgl_root() {
  if [[ -n "${USP_LVGL_ROOT:-}" ]]; then
    if [[ ! -f "$USP_LVGL_ROOT/lvgl.h" ]]; then
      echo "ERROR: invalid USP_LVGL_ROOT: $USP_LVGL_ROOT" >&2
      return 78
    fi
  else
    local candidates=()
    local path
    for path in "$ROOT"/firmware/.esphome/.espressif/service_*/lvgl__lvgl_9.5.0_*; do
      if [[ -f "$path/lvgl.h" ]]; then
        candidates+=("$path")
      fi
    done
    if (( ${#candidates[@]} != 1 )); then
      echo "ERROR: expected one pinned LVGL 9.5.0 source, found ${#candidates[@]}" >&2
      return 78
    fi
    USP_LVGL_ROOT="${candidates[0]}"
  fi
  validate_lvgl_version || return $?
  export USP_LVGL_ROOT
}
resolve_lvgl_root
if [[ "${CHECK_LVGL_ROOT:-0}" == "1" ]]; then
  printf "REGRESSION_LVGL_ROOT=PASS path=%s\n" "$USP_LVGL_ROOT"
  exit 0
fi

if [[ -z "${PYTHON_BIN:-}" ]]; then
  for candidate in \
    "$ROOT/.qa-venv/bin/python3" \
    "$ROOT/../.qa-venv/bin/python3"; do
    if [[ -x "$candidate" ]]; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
  PYTHON_BIN="${PYTHON_BIN:-python3}"
fi
export USP_CONFIG="${USP_CONFIG:-$ROOT/firmware/ukraine-status-panel.yaml}"
export USP_ADDRESS="${USP_ADDRESS:-ukraine-status-panel.local}"
CURRENT_PROFILE="$ROOT/firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
cd "$ROOT/tests"
# Some tests need files that only the private project tree has. They are listed
# in tests/regression-needs.txt and skipped only while the file is missing.
declare -A NEEDS REASONS
while IFS='|' read -r name need reason; do
  [[ -z "$name" || "$name" == \#* ]] && continue
  NEEDS[$name]="$need"
  REASONS[$name]="$reason"
done < regression-needs.txt
PASSED=0
SKIPPED=0
need_is_met() {
  # "path" must exist; with "path::text" the file must also contain the text.
  local path="${1%%::*}"
  [[ "$path" == /* ]] || path="$ROOT/$path"
  [[ -e "$path" ]] || return 1
  [[ "$1" != *::* ]] || grep -qF -- "${1#*::}" "$path"
}
skip_without_needs() {
  local need="${NEEDS[$1]:-}"
  if [[ -z "$need" ]] || need_is_met "$need"; then return 1; fi
  printf '\n==> %s [SKIP: %s; needs %s]\n' "$1" "${REASONS[$1]}" "$need"
  SKIPPED=$((SKIPPED + 1))
}
run() {
  if skip_without_needs "$1"; then return 0; fi
  printf '\n==> %s\n' "$1"
  "$PYTHON_BIN" "$1"
  PASSED=$((PASSED + 1))
}
run_current() {
  # Repeat a check of an older profile on the current one: TEST OPTION.
  printf '\n==> %s [current profile]\n' "$1"
  "$PYTHON_BIN" "$1" "$2" "$CURRENT_PROFILE"
  PASSED=$((PASSED + 1))
}
run_profile() {
  if skip_without_needs "$1"; then return 0; fi
  # Profile-specific tests use their reviewed historical YAML by default.
  # The suite-wide USP_CONFIG points to an older production configuration.
  printf '\n==> %s [profile fixture]\n' "$1"
  env -u USP_CONFIG "$PYTHON_BIN" "$1"
  PASSED=$((PASSED + 1))
}

SETTLE_S="${USP_REGRESSION_SETTLE_S:-4}"
RUN_LIVE="${USP_RUN_LIVE:-0}"
run_live() {
  if [[ "$RUN_LIVE" != "1" ]]; then
    printf '\n==> %s [SKIP: set USP_RUN_LIVE=1 for physical-device QA]\n' "$1"
    return 0
  fi
  run "$1"
  sleep "$SETTLE_S"
}
run_live_no_settle() {
  if [[ "$RUN_LIVE" != "1" ]]; then
    printf '\n==> %s [SKIP: set USP_RUN_LIVE=1 for physical-device QA]\n' "$1"
    return 0
  fi
  run "$1"
}
run regression-toolchain-guard.py
run periodic-ui-gate-static.py
run wifi-icon-static.py
run wifi-foreground-stability-static.py
run battery-support-static.py
run battery-model-native.py
run panel-battery-presence-native.py
run mains-header-native.py
run mains-color-xtensa-syntax.py
run shelly-production-readback-native.py
run mains-online-evidence-native.py
run lvgl-bootstrap-codegen.py
run lvgl-2026-10-host-debug-static.py
run palette-redraw-path-static.py
run map-render-batching-static.py
run dashboard-cooperative-refresh-static.py
run alert-render-refresh-gate-static.py
run map-nav-refresh-exit-guard-static.py
run lvgl-startup-profile-static.py
run lvgl-native-resolution-static.py
run lvgl-refresh-phase-profile-static.py
run lvgl-refresh-profile-native.py
run lcd-refresh-health-stage-native.py
run lcd-flush-outcome-native.py
run lcd-flush-path-evidence-static.py
run lcd-flicker-evidence-readiness-native.py
run lcd-readonly-coverage-upgrade-native.py
run lcd-frame-event-correlate-native.py
run lcd-stage-flash-correlate-native.py
run lcd-frame-queue-correlation-native.py
run lcd-frame-event-ring-native.py
run lcd-frame-isr-trace-native.py
run lcd-frame-freertos-queue-native.py
run lcd-frame-spsc-handoff-native.py
run lcd-frame-spsc-jsonl-end-to-end.py
run lcd-frame-spsc-xtensa-syntax.py
run lcd-frame-freertos-xtensa-syntax.py
run lcd-refresh-health-overlay-native.py
run lcd-health-qa-profile-static.py
run lcd-health-qa-mains-parity-native.py
run lcd-health-qa-telemetry-native.py
run lcd-health-qa-telemetry-xtensa.py
run lcd-qa-single-owner-static.py
run lcd-refresh-health-overlay-xtensa.py
run lcd-flicker-readonly-observer-native.py
run lcd-uart-reset-risk-native.py
run lcd-switch-evidence-gate-native.py
run lvgl-rgb-native-diagnostics-static.py
run lcd-rgb-counter-timeline-native.py
run vsync477-trace-audit-native.py
run header-usage-audit-native.py
run render-audit-snapshot-native.py
run page-audit-snapshot-native.py
run map-trace-snapshot-native.py
run frame-correlation-bounds-native.py
run stage-correlation-integrity-native.py
run long471-snapshot-native.py
run memory-window472-analyze-native.py
run mcu-board-contract-native.py
run panel-optional-sensors-readonly-native.py
run offline-smoke-bounded-native.py
run lcd-marker-publication-native.py
run qr423-snapshot-integrity-native.py
run rgb-observability-snapshot-native.py
run manual-page-marker-validation-native.py
run lcd-rgb-sampled-coverage-native.py
run lcd-422-evidence-readiness-native.py
run lcd-422-uart-evidence-native.py
run lcd-422-approval-boundary-native.py
run lcd-422-owner-rgb-crossbind-native.py
run lcd-422-historical-visual-native.py
run firmware-422-release-gap-matrix-native.py
run firmware-423-release-evidence-native.py
run firmware-423-proof-contract-native.py
run cleanup-obsolete-esphome-provenance-native.py
run firmware-423-buildtree-provenance-native.py
run firmware-423-source-closure-native.py
run qr423-source-escrow-native.py
run qr423-original-ninja-pin-native.py
run firmware-423-compiler-input-graph-native.py
run firmware-423-ninja-header-index-native.py
run firmware-423-ninja-header-current-hashes-native.py
run qr423-postpower-readonly-native.py
run qr423-postpower-evidence-native.py
run qr423-cross-session-continuity-native.py
run qr424-postota-longitudinal-native.py
run qr424-release-evidence-native.py
run qr425-map-entry-no-global-freeze-static.py
run qr425-map-entry-no-global-freeze-native.py
run qr426-map-label-cache-static.py
run qr426-map-label-cache-native.py
run qr426-production-projection-static.py
run qr426-production-projection-native.py
run qr426-offline-release-gate-static.py
run qr426-offline-release-gate-native.py
run qr426-map-transition-log-static.py
run qr426-map-transition-log-native.py
run qr427-map-exit-probe-static.py
run qr427-map-exit-probe-native.py
run qr427-map-exit-trace-static.py
run qr427-map-exit-trace-native.py
run qr427-shared-render-phase-static.py
run qr427-shared-render-phase-native.py
run qr427-page-load-work-static.py
run qr427-page-load-work-native.py
run qr428-fullscreen-color-guard-static.py
run qr428-fullscreen-color-guard-native.py
run qr428-fullscreen-color-guard-negative.py
run lcd-rgb-transition-observability-native.py
run manual-page-correlation-native.py
run manual-page-correlation-isolation-static.py
run lcd-page-transition-total-native.py
run lcd-page-counter-float32-native.py
run lcd-page-counter-quality-native.py
run lcd-page-pair-generation-native.py
run lcd-page-atomic-snapshot-native.py
run lcd-page-task-snapshot-producer-native.py
run lcd-page-navigation-parity-native.py
run r43316-transition-release-gate-native.py
run r43316-transition458-native.py
run lcd-page-switch-stress-native.py
run lcd-task-snapshot-header-native.py
run lcd-task-snapshot-header-xtensa.py
run lcd-freertos-mailbox-native.py
run lcd-freertos-mailbox-xtensa.py
run lcd-freertos-mailbox-isolation-static.py
run lcd-task-owner-guard-native.py
run lcd-task-owner-guard-xtensa.py
run lcd-task-owner-guard-isolation-static.py
run lcd-rgb-native-readonly-capture-native.py
run lcd-rgb-capture-analyze-pipeline-native.py
run lcd-rgb-native-failclosed-native.py
run future-physical-candidate-projection-static.py
run lcd-flicker-trace-analyze-native.py
run lcd-qa-counter-quality-native.py
run lcd-flicker-baseline-compare-native.py
run lcd-session-compare-native.py
run lcd-flicker-event-marker-native.py
run lcd-uart-refresh-analyze-native.py
run entrypoint-recovery-io-native.py
run entrypoint-recovery-state-native.py
run entrypoint-recovery-operator-native.py
run codegen478-runner-native.py
run codegen478-export-native.py
run codegen478-admission-native.py
run shelly-offline-online-acceptance-native.py
run shelly-lcd-offline-smoke-native.py
run shelly-em50-live-parity-native.py
run shelly-build-voltage-preflight-native.py
run shelly-build-window-native.py
run shelly-build-rpc-shape-native.py
run lcd-health-qa-build-native.py
run shelly-model-source-audit-native.py
run shelly-rpc-reference-parser-native.py
run shelly-pro3em-capture-gate-native.py
run shelly-3ct63-installed-offline-native.py
run shelly-3ct63-first-contact-native.py
run shelly-pro3em-firmware-preview-static.py
run shelly-pro3em-preview-nvs-native.py
run shelly-pro3em-firmware-parser-native.py
run shelly-pro3em-strict-preview-static.py
run shelly-pro3em-freshness-native.py
run shelly-pro3em-fresh-parser-native.py
run shelly-pro3em-fresh-preview-static.py
run shelly-pro3em-446-ui-native.py
run shelly-pro3em-edge-native.py
run shelly-pro3em-powerloss450-native.py
run shelly-pro3em-edge447-static.py
run shelly-pro3em-edge447-parser-native.py
run shelly-pro3em-warning448-native.py
run pro3em-phase-quality451-native.py
run pro3em-phase-quality451-scope-native.py
run review433-exact451-software-gate-native.py
run esphome451-preview-toolchain-native.py
run review433-exact-448-release-gate-native.py
run esphome-2026-11-migration449-native.py
run lvgl96-migration450-native.py
run review433-exact450-release-gate-native.py
run r43315-sht45-readonly-preflight-native.py
run lvgl96-direct-sync-native.py
run shelly-3ct63-retired-hardware-gate-native.py
run shelly-3ct63-no-ip-poller-native.py
run shelly-3ct63-phase-frame-native.py
run shelly-3ct63-session-native.py
run shelly-rpc-stage-native.py
run shelly-rpc-stage-parity-native.py
run shelly-profile-stage-native.py
run shelly-identity-stage-native.py
run shelly-device-pin-stage-native.py
run shelly-migration-stage-native.py
run shelly-recovery-stage-native.py
run shelly-ui-stage-native.py
run shelly-web-settings-stage-native.py
run shelly-web-import-stage-native.py
run shelly-host-migration-contract-native.py
run shelly-candidate-poller-native.py
run shelly-poller-pin-required-static.py
run shelly-idf-transport-stage-native.py
run shelly-presentation-stage-native.py
run shelly-xtensa-compile-stage.py
run shelly-shared-snapshot-native.py
run shelly-next-source-guard-native.py
run shelly-next-esphome-stage-native.py
run shelly-next-refresh-static.py
run shelly-next-confirmation-revoke-static.py
run shelly-next-web-qa-native.py
run shelly-qa-build-space-guard-native.py
run artifact-retention-native.py
run artifact-retention-critical450-native.py
run owner-readiness-missing-proof-native.py
run shelly-host-reset-audit-native.py
run lvgl-native-copy-policy-native.py
run lvgl-allocation-recovery-native.py
run lvgl-direct-sync-copy-native.py
run lvgl-native-copy-dma-static.py
run qa-dma-timeout-lifetime-native.py
run dma-transfer-guard-native.py
run dma-permanent-missing-callback-native.py
run r43308-dma-state-sweep450-native.py
run r43308-lcd-epoch-gate-native.py
run r43308-rgb-trace441-native.py
run r43308-derived441-evidence-native.py
run r43308-native-log441-evidence-native.py
run hardware-probe-journal-test.py
run progress-state-native.py
run progress-owner-status-native.py
run checkpoint-writer-native.py
run work-checkpoint-native.py
run lvgl-startup-handoff-static.py
run lvgl-home-card-handoff-static.py
run lvgl-first-paint-sync-static.py
run lvgl-home-transparent-first-paint-static.py
run lvgl-home-frame-cache-static.py
run lvgl-home-frame-resident-static.py
run lvgl-home-fast-first-paint-static.py
run home-cache-freshness-static.py
run home-runtime-cache-disabled-static.py
run home-text-delivery-static.py
run weather-lcd-delivery-static.py
run indoor-lcd-delivery-static.py
run indoor-lcd-delivery-native.py
run rgb-display-stability-static.py
run rgb-cache-line-config.py
run rgb-timeout-recovery-static.py
run lvgl-display-failure-static.py
run dashboard-map-single-region-refresh-static.py
run shared-settings-backend-static.py
run hardware-options-static.py
run optional-sht4x-state-model.py
run optional-sht4x-reprobe-native.py
run optional-sht4x-conversion-native.py
run optional-sht4x-component-injection-native.py
run optional-sht4x-reprobe-static.py
run weather-indoor-static.py
run room-history-model.py
run room-history-native.py
run room-history-time-order-native.py
run room-history-static.py
run room-aggregate-history-native.py
run room-cursor-migration-native.py
run room-clock-recovery-native.py
run room-clock-recovery-static.py
run nvs-startup-preserve-static.py
run nvs-startup-preserve-native.py
run room-aggregate-history-static.py
run history-persistence-native.py
run history-subgroup-native.py
run history-date-layout-static.py
run room-chart-model.py
run semantic-production-native.py
run room-page-static.py
run_profile room-weather-quality-native.py
run r43315-room-weather456-native.py
run weather-no-scroll-static.py
run weather-card-style-static.py
run weather-touch-layout.py
run weather-touch-lvgl-native.py
run power-touch-layout.py
run_profile power-timeline-native.py
run r43314-offline-confidence450-native.py
run r43313-settings450-host-attestation-native.py
run power-touch-lvgl-native.py
run settings-touch-layout.py
run settings-hitbox-pilot-native.py
run settings-sound-titles-native.py
run_current settings-sound-titles-native.py --source
run_profile settings-change-feedback-native.py
run_current settings-change-feedback-native.py --config
run settings-sound-titles-width-generated.py
run settings-touch-lvgl-native.py
run ui-touch-diagnostic-static.py
run lcd-navigation-static.py
run navigation-text-catalog-native.py
run footer-navigation-text-catalog-native.py
run fullscreen-context-text-catalog-native.py
run settings-text-catalog-native.py
run history-text-catalog-native.py
run diagnostics-text-catalog-native.py
run diagnostics-runtime-text-native.py
run optional-hardware-text-native.py
run indoor-entry-text-native.py
run weather-page-text-native.py
run map-page-text-catalog-native.py
run power-page-text-catalog-native.py
run home-page-text-catalog-native.py
run sound-controls-text-catalog-native.py
run alarm-controls-text-catalog-native.py
run room-ui-text-catalog-native.py
run clock-ui-text-catalog-native.py
run source-status-text-catalog-native.py
run room-summary-text-native.py
run spotify-page-static.py
run spotify-pkce-static.py
run spotify-pkce-native.py
run spotify-auth-return-static.py
run spotify-auth-return-native.py
run spotify-auth-adapter-static.py
run spotify-auth-adapter-native.py
run spotify-session-vault-native.py
run spotify-session-lifecycle-native.py
run spotify-session-coordinator-native.py
run spotify-session-persistence-static.py
run spotify-local-session-key-native.py
run spotify-flash-stack-static.py
run spotify-esp-stack-report-native.py
run spotify-flash-stack-native.py
run spotify-token-worker-native.py
run spotify-token-worker-static.py
run spotify-playback-model-native.py
run spotify-playback-model-static.py
run spotify-player-transport-native.py
run spotify-player-transport-static.py
run spotify-playback-worker-native.py
run spotify-playback-worker-static.py
run spotify-playback-presentation-native.py
run spotify-lcd-helper-native.py
run spotify-controls-static.py
run spotify-live-web-controls-static.py
run spotify-longrun-readonly-native.py
run spotify-power-recovery-offline-gate-native.py
run spotify-stage4-native.py
run spotify-stage4-static.py
run spotify-stage4-lcd-static.py
run spotify-artwork-plan-native.py
run spotify-artwork-transport-native.py
run spotify-artwork-frames-native.py
run spotify-artwork-decoder-native.py
run spotify-artwork-decoder-static.py
run spotify-artwork-cache-native.py
run spotify-artwork-retention-native.py
run spotify-artwork-lcd-native.py
run spotify-playback-presentation-static.py
run spotify-auth-page-static.py
run lcd-map-expand-static.py
run lcd-fullscreen-navigation-static.py
run swipe-navigation-native.py
run touch-event-time-native.py
run gt911-fault-native.py
run touch-event-time-static.py
run i18n-glyph-coverage-static.py
run clock-presentation-native.py
run header-time-validity-static.py
run home-header-layout.py
run home-mains-header-source-static.py
run home-power-text-layout.py
run home2-primary-state-static.py
run alarm-schedule-native.py
run alarm-nvs-native.py
run r43304-alarm-nvs453-native.py
run alarm-kyiv-timezone-native.py
run alarm-controls-static.py
run alarm-audio-policy-native.py
run alarm-switch-boot-native.py
run clock-page-static.py
run screen-transition-static.py
run stripe-bandwidth-static.py
run stripe-bandwidth-native.py
run project-header-closure-static.py
run neptun-primary-static.py
run neptun-scanner-native.py
run r43302-neptun-schema453-native.py
run neptun-source-freshness-native.py
run r43303-neptun-freshness453-native.py
run neptun-threat-body-limit-native.py
run neptun-threat-body-cap-native.py
run region-preferences-native.py
run neptun-only-static.py
run neptun-refresh-native.py
run starlink-gps-native.py
run shelly-em50-static.py
run shelly-config-generation-native.py
run outage-calendar-native.py
run outage-frame-native.py
run r43305-outage-frame453-native.py
run r43305-power-view-atomic-native.py
run r43305-power-view-home455-native.py
run r43305-power-view-full456-native.py
run r43317-456-codegen-guard-native.py
run r43317-456-generated-xtensa-syntax-native.py
run outage-order-native.py
run r43306-outage-order453-native.py
run stale-wrap-native.py
run outage-schema-native.py
run outage-group-scanner-native.py
run outage-yasno-schema-static.py
run home-cache-context-native.py
run neptun-threat-points-native.py
run neptun-threat-icons-static.py
run fullscreen-region-watch-native.py
run_current fullscreen-region-watch-native.py --config
run r43318-region-watch452-native.py
run r43318-region-watch457-native.py
run review433-exact452-software-gate-native.py
run outage-mirror-date-format-risk-native.py
run outage-mirror-date453-scope-native.py
run review433-exact453-software-gate-native.py
run owner-intent453-no-go-native.py
run review433-source-profile453-native.py
run review433-ota453-preview-blocked-native.py
run review433-ota454-production-profile-native.py
run r43317-consolidated453-454-native.py
run firmware-build-headroom-native.py
run compile-preview-headroom-static.py
run stable-markers-native.py
run_current stable-markers-native.py --source
run r43307-stable-markers453-native.py
run threat-silhouette-assets-native.py
run threat-silhouettes-static.py
run ui-design-tokens-native.py
run r43312-ui-style453-native.py
run r43312-power-style457-native.py
run r43312-room-palette458-native.py
run r43317-458-generated-xtensa-native.py
run r43317-exact458-frozen-release-gate-native.py
run r43310-deterministic-web459-native.py
run r43310-frozen459-release-native.py
run r43317-457-generated-xtensa-native.py
run r43313-settings453-host-receipt-native.py
run r43313-settings458-native.py
run r43314-home-power453-native.py
run r43314-home-power458-native.py
run r43314-outage-confidence460-native.py
run_current r43314-outage-confidence460-native.py --config
run r43315-weather-quality461-native.py
run r43317-frozen461-release-native.py
run review433-readiness461-native.py
run r43313-network-qr462-native.py
run r43314-visible-outage463-native.py
run_current r43314-visible-outage463-native.py --config
run outage-ahead-native.py
run shelly-new-address-native.py
run r43317-codegen463-path-audit-native.py
run review433-readiness463-native.py
run review433-expanded461-native.py
run alert-source-policy-native.py
run alert-sources-native.py
run alert-snapshot-native.py
run panel-notices-native.py
run aida64-native.py
run first-stage481-native.py
run tryvoha-reference-contract-native.py
run tryvoha-json-envelope-native.py
run tryvoha-https-transport-native.py
run tryvoha-offline-pipeline-native.py
run tryvoha-bounded-contract-native.py
run tryvoha-runtime-readiness-static.py
run firmware-release-evidence-doctor-native.py
run review433-image-proof-native.py
if [[ -n "${USP_LVGL_ROOT:-}" ]]; then
  run lcd-navigation-lvgl-native.py
else
  printf '\n==> LVGL pointer host check [SKIP: set USP_LVGL_ROOT to real LVGL sources]\n'
fi
run region-temperature-model-native.py
run region-temperature-static.py
run weather-integrity-native.py
run weather-snapshot-native.py
run weather-current-native.py
run weather-time-context-native.py
run weather-view-native.py
run weather-current-static.py
run weather-refresh-gate-native.py
run weather-refresh-gate-static.py
run weather-forecast-ui-static.py
run weather-details-static.py
run weather-details-native.py
run weather-icons-static.py
run weather-conditions-native.py
run weather-time-native.py
run weather-geocoder-native.py
run weather-geocoder-static.py
run weather-snapshot-static.py
run web-ui-safe-surface-static.py
run web-security-debug-static.py
run web-r07-semantics-static.py
run local-password-recovery-native.py
run web-credential-ownership-native.py
run web-origin-policy-native.py
run web-status-diagnostics-static.py
run web-ui-custom-static.py
run spotify-web-status-static.py
run web-sse-psram-buffer-static.py
run json-serialization-buffer-psram-static.py
run interactive-preference-sync-static.py
run web-ui-build-static.py
run web-ui-builder-cli-native.py
run web-ui-size-budget-native.py
run web-viewport-static.py
run web-ui-static-source-native.py
run web-safe-config-static.py
run web-safe-restore-static.py
run web-reset-flows-static.py
run ota-readiness-static.py
run boot-health-policy-host.py
run ota-compat-contract-static.py
run ota-profile-native.py
run ota-signature-static.py
run ota-trust-status-static.py
run ota-device-verifier-static.py
run ota-version-policy-host.py
run ota-esp32-rng-static.py
run ota-device-manifest-static.py
run ota-device-image-static.py
run ota-image-stream-model.py
run ota-candidate-session-static.py
run ota-candidate-session-model.py
run ota-web-preflight-static.py
run ota-web-session-static.py
run ota-session-expiry-static.py
run ota-guard-concurrency-native.py
run ota-guard-concurrency-static.py
run ota-rate-limit-static.py
run ota-rate-limit-model.py
run ota-commit-arm-static.py
run ota-commit-arm-model.py
run ota-writer-transaction-static.py
run ota-writer-transaction-model.py
run ota-writer-web-static.py
run ota-writer-web-model.py
run ota-writer-recovery-static.py
run ota-writer-recovery-model.py
run ota-flash-backend-static.py
run ota-write-pipeline-static.py
run ota-write-pipeline-model.py
run ota-post-write-validator-static.py
run ota-post-write-validator-model.py
run ota-activation-policy-static.py
run ota-activation-policy-model.py
run ota-activation-ticket-static.py
run ota-activation-ticket-model.py
run ota-boot-activation-backend-static.py
run ota-boot-activation-backend-model.py
run ota-activation-coordinator-static.py
run ota-activation-coordinator-model.py
run ota-rollback-health-policy-static.py
run ota-rollback-health-policy-model.py
run ota-rollback-confirm-backend-static.py
run ota-rollback-confirm-backend-model.py
run ota-rollback-confirm-coordinator-static.py
run ota-rollback-confirm-coordinator-model.py
run web-config-roundtrip-static.py
run web-integrations-static.py
run web-location-static.py
run web-wifi-scan-static.py
run wifi-scan-loop-native.py
run wifi-scan-results-native.py
run wifi-scan-power-native.py
run web-ssid-bidi-static.py
run web-address-privacy-static.py
run web-network-apply-static.py
run webui-qr-url-native.py
run webui-qr-lcd-static.py
run webui-qr-public-generator-static.py
run secret-text-native.py
run secret-text-contract-static.py
run network-https-gate-static.py
run http-retry-after-native.py
run http-retry-after-static.py
run network-gate-priority-native.py
run network-heap-pressure-static.py
run web-ui-ux-static.py
run web-ui-r10-coverage-static.py
run web-layout-static.py
run web-static-optimized-native.py
run web-browser-qa-native.py
run design-system-m3-static.py
run design-system-operate-static.py
run design-polish-v2-style-static.py
run docs-baseline-consistency-static.py
run captive-portal-no-ota-static.py
run production-api-profile-static.py
run public-history-mutation-surface-static.py
run production-build-guard-static.py
run source-release-portability.py
run live-probe-version-safety-static.py
run static-test-version-safety.py
run firmware-version-change-native.py
run regression-live-gate-static.py
run ci-regression-dependency.py
run ci-release-integrity-native.py
run confirmation-native.py
run review-safety-config.py
run digest-auth-state-native.py
run digest-session-native.py
run digest-auth-request-native.py
run web-auth-rejection-native.py
run digest-auth-replay-static.py
run button-text-generator-exec.py
run ../scripts/validate-web-manifest.py
run web-first-run-static.py
run public-release-metadata-static.py
run public-release-image-native.py
run public-candidate-artifact-native.py
run online-update-native.py
run public-update-files.py
run web-installer-design-static.py
run web-installer-runtime-static.py
run fullscreen-fast-assets-equivalence.py
run fullscreen-tiled-assets-static.py
run fullscreen-tiled-outline-equivalence.py
run fullscreen-cache-equivalence.py
run fullscreen-cold-native.py
run fullscreen-cold-static.py
run dashboard-map-cache-static.py
run dashboard-map-dirty-area-native.py
run dashboard-map-partial-invalidation-static.py
run alert-region-batch-native.py
run alert-region-worker-static.py
run map-color-shared-static.py
run map-color-shared-native.py
run map-render-primitives-shared-native.py
run map-run-span-shared-native.py
run map-present-gate-native.py
run map-present-gate-static.py
run map-cold-fragment-shared-native.py
run map-run-painter-shared-native.py
run dashboard-home-localization-gate-static.py
run dashboard-home-render-mask-static.py
run dashboard-cache-equivalence.py
run analyze_map_geometry_current.py
run room-period-chart-native.py
run room-period-text-native.py
run room-period-ui-static.py
run restart-confirm-text-catalog-native.py
run github-release-latest-native.py
run review433-map-trace-source-static.py
run review433-outage-redraw-source-static.py
run review433-active-release-native.py
run regression-critical-registration-static.py

run_live shared-settings-live-probe.py
run_live web-ui-hardware-probe.py
run_live web-config-persistence-live-probe.py
run_live web-ui-custom-live-probe.py
run_live web-wifi-scan-live-probe.py
run_live web-sse-memory-live-probe.py
run_live web-status-diagnostics-live-probe.py
run_live optional-hardware-live-probe.py
run_live r48_ui_page_smoke.py
run_live ui-regression-live-v2.py
run_live semantic-region-status-live-probe.py
run_live region-threat-ui-live-probe.py
run_live palette-live-probe.py
run_live neptun-status-palette-live-probe.py
run_live_no_settle r48_runtime_stability.py
if [[ "${USP_RUN_ALERT_CACHE:-0}" == "1" ]]; then
  run_live dashboard-alert-cache-live-probe.py
  run_live_no_settle r48_runtime_stability.py
fi
if [[ "${USP_RUN_BROWSER:-0}" == "1" ]]; then
  if [[ -z "${PLAYWRIGHT_BROWSERS_PATH:-}" ]] &&       [[ -d "$ROOT/../.qa-tools/playwright" ]]; then
    export PLAYWRIGHT_BROWSERS_PATH="$ROOT/../.qa-tools/playwright"
  fi
  "${NODE_BIN:-$ROOT/../.qa-tools/node/bin/node}" "$ROOT/tests/spotify-auth-return-browser.cjs"
  "${NODE_BIN:-$ROOT/../.qa-tools/node/bin/node}" "$ROOT/tests/spotify-auth-page-browser.cjs"
  for spotify_source in firmware/webui/usp-web-ui.src.js firmware/webui/usp-web-ui.js; do
    "${NODE_BIN:-$ROOT/../.qa-tools/node/bin/node}" "$ROOT/tests/spotify-web-status-browser.cjs" --script "$ROOT/$spotify_source"
  done
  bash "$ROOT/scripts/test-web-forms.sh"
  bash "$ROOT/scripts/test-web-layout.sh"
  PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$ROOT/../.qa-tools/playwright}" "${NODE_BIN:-$ROOT/../.qa-tools/node/bin/node}" "$ROOT/tests/web-installer-design-browser.cjs"
  PORTAL_NODE="$(command -v node || true)"
  if [[ -z "$PORTAL_NODE" ]]; then
    PORTAL_NODE="$ROOT/../.qa-tools/node/bin/node"
  fi
  "$PORTAL_NODE" "$ROOT/tests/captive-portal-ui-browser.cjs"
else
  printf '\n==> Web form browser checks [SKIP: set USP_RUN_BROWSER=1]\n'
fi
printf '\nTests passed: %d, skipped: %d\n' "$PASSED" "$SKIPPED"
printf '\nRegression suite: PASS\n'
