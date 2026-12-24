#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ESPHOME_BIN="/opt/esphome-2026.11.0/bin/esphome"
PYTHON_BIN="$ROOT/../.qa-venv/bin/python3"
HEADROOM="$ROOT/scripts/check-firmware-build-headroom.py"
LOCK="$ROOT/.work-state/production-build.lock"
CONFIG=""
CHECK_ONLY=false

usage() {
  cat <<'EOF'
Usage: scripts/compile-preview-safe.sh --config FIRMWARE.yaml [--check-only]

Safely compile an ESPHome 2026.11.0 preview.
Require at least 6 GiB free before compilation and use exclusive build lock.
Does not flash, OTA, restart or change the live Device Builder.

Options:
  --config FILE  Explicit YAML inside firmware/ (required)
  --check-only   Check toolchain/config/disk and exit; never compile
  -h, --help     Show this help and exit
EOF
}

while (( $# )); do
  case "$1" in
    --config)
      (( $# >= 2 )) || { usage >&2; exit 2; }
      CONFIG="$2"; shift 2 ;;
    --check-only)
      CHECK_ONLY=true; shift ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$CONFIG" ]] || { echo "--config is required" >&2; exit 2; }
[[ -f "$CONFIG" ]] || { echo "Configuration file is missing" >&2; exit 2; }
CONFIG="$(realpath -e -- "$CONFIG")"
if [[ "$CONFIG" != "$ROOT"/firmware/*.yaml ]]; then
  echo "Preview YAML must be inside firmware/" >&2
  exit 2
fi
[[ -x "$ESPHOME_BIN" ]] || { echo "ESPHome 2026.11 is missing" >&2; exit 78; }
version="$("$ESPHOME_BIN" version)"
[[ "$version" == "Version: 2026.11.0" ]] || {
  echo "Expected ESPHome 2026.11.0, got $version" >&2
  exit 78
}
[[ -x "$PYTHON_BIN" ]] || { echo "QA Python unavailable" >&2; exit 78; }

if [[ "$CHECK_ONLY" == true ]]; then
  "$PYTHON_BIN" "$HEADROOM" --path "$ROOT" --min-gib 6
  echo "PREVIEW_BUILD_CHECK_ONLY=PASS"
  exit 0
fi

exec 9>"$LOCK"
if ! flock -n 9; then
  echo "Preview or production build already running" >&2
  exit 75
fi
"$PYTHON_BIN" "$HEADROOM" --path "$ROOT" --min-gib 6
before="$(sha256sum "$CONFIG" | cut -d' ' -f1)"
echo "PREVIEW_BUILD_START config_sha256=$before"
"$ESPHOME_BIN" compile "$CONFIG"
after="$(sha256sum "$CONFIG" | cut -d' ' -f1)"
if [[ "$before" != "$after" ]]; then
  echo "Preview YAML changed during build; discard result" >&2
  exit 86
fi
echo "PREVIEW_BUILD_PASS config_sha256=$after"
echo "This does not authorize OTA or physical firmware acceptance."
