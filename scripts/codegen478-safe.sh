#!/usr/bin/env bash
# Admission for isolated .478 C++ generation only, never a full build.
set -euo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
TOOL=/opt/esphome-2026.11.1/bin/esphome
QA="$ROOT/../.qa-venv/bin/python3"
CONFIG=firmware/ukraine-status-panel-esphome-migration-preview-0.115.478-dev.yaml
export ESPHOME_DATA_DIR="$ROOT/firmware/.esphome"
TREE=firmware/.esphome/.esphome/build/usp-esphome-migration-preview-0-115-478
LEGACY_TREE=firmware/.esphome/build/usp-esphome-migration-preview-0-115-478
PARENT=artifacts/ai-quota466-20261123/preview477-b0-full-20261125-080628
PIN=6981531950d6c9f0bca6d2864a18191d30c66fb6729ef362a617566e15ef0b36
case "${1:---check-only}" in
  -h|--help)
    echo "Usage: scripts/codegen478-safe.sh [--check-only|--generate]"
    echo "Pinned ESPHome 2026.11.1; generation blocked pending reviewed source closure."
    exit 0 ;;
  --check-only|--generate) MODE="${1:---check-only}" ;;
  *) echo "Unsupported argument" >&2; exit 2 ;;
esac
(( $# <= 1 )) || exit 2
[[ -x "$TOOL" && -x "$QA" ]] || exit 78
[[ "$("$TOOL" version)" == "Version: 2026.11.1" ]] || exit 78
[[ -f .work-state/production-build.lock && ! -L .work-state/production-build.lock ]] || exit 75
exec 9<.work-state/production-build.lock
flock -n 9 || { echo "CODEGEN478=BLOCKED lock"; exit 75; }
[[ ! -e "$TREE" && ! -L "$TREE" && ! -e "$LEGACY_TREE" && ! -L "$LEGACY_TREE" ]] || {
  echo "CODEGEN478=BLOCKED existing tree; inspect before retry"; exit 75;
}
[[ "$(realpath -m "$TREE")" == "$ROOT/$TREE" ]] || exit 75
[[ "$(realpath -m "$LEGACY_TREE")" == "$ROOT/$LEGACY_TREE" ]] || exit 75
printf '%s  %s\n' "$PIN" "$CONFIG" | sha256sum --check --strict
sha256sum --check --strict "$PARENT/admission.sha256"
sha256sum --check --strict "$PARENT/frozen.sha256"
"$QA" scripts/mcu-board-contract.py --config "$CONFIG"
# Preserve the 6 GiB project floor plus a conservative 256 MiB codegen buffer.
"$QA" - "$ROOT" <<'PY'
from pathlib import Path
import shutil
import sys
free = shutil.disk_usage(Path(sys.argv[1])).free
minimum = 6 * 1024**3 + 256 * 1024**2
print(f"CODEGEN478_HEADROOM free_bytes={free} required_bytes={minimum}")
if free < minimum:
    sys.exit(75)
PY
if [[ "$MODE" == "--check-only" ]]; then
  echo "CODEGEN478=ADMISSION_PASS source_closure=PENDING generation=BLOCKED"
  exit 0
fi
echo "CODEGEN478=BLOCKED reviewed source closure required" >&2
exit 75
