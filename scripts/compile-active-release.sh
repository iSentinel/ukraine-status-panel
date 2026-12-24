#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PRODUCTION="$ROOT/firmware/ukraine-status-panel-outage-redraw-r2-production-0.115.433-dev.yaml"
PYTHON="/root/config/.qa-venv/bin/python3"

usage() {
  cat <<EOF
Usage: $0 [--dry-run|--fingerprint|--compile] [-h|--help]

Strict QR433-only production build entrypoint. Does not perform OTA.
  --dry-run      Verify pinned QR433 production path and hash (default)
  --fingerprint  Print guarded production input SHA256, no compilation
  --compile      Compile selected QR433 under existing exclusive build lock
  -h, --help     Display this help
EOF
}

mode="--dry-run"
if (( $# == 1 )); then
  mode="$1"
fi
case "$mode" in
  --dry-run|--fingerprint|--compile) ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
(( $# <= 1 )) || { usage >&2; exit 2; }
"$PYTHON" "$ROOT/scripts/review433-active-release.py" verify \
  --role production --config "$PRODUCTION"
if [[ "$mode" == --dry-run ]]; then
  printf 'QR433_ACTIVE_COMPILE_DRY_RUN=PASS version=0.115.433-dev no_ota=true\n'
  exit 0
fi
if [[ "$mode" == --fingerprint ]]; then
  USP_PRODUCTION_CONFIG="$PRODUCTION" bash "$ROOT/scripts/compile-production.sh" \
    --fingerprint
  exit
fi
USP_PRODUCTION_CONFIG="$PRODUCTION" bash "$ROOT/scripts/compile-production.sh"
"$PYTHON" "$ROOT/scripts/review433-active-release.py" verify \
  --role production --config "$PRODUCTION"
printf 'QR433_ACTIVE_COMPILE=PASS no_ota=true\n'
