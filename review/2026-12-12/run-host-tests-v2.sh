#!/usr/bin/env bash
# Reproduce the exact December 12 review fixtures; never build or flash ESP32.
set -euo pipefail
if [[ ${1:-} == -h || ${1:-} == --help ]]; then
  printf '%s\n' 'Usage: run-host-tests-v2.sh ARDUINOJSON_7_4_3_INCLUDE' \
    'Exit 0: 10 host fixtures pass; 1: integrity or test failure; 2: missing/wrong dependency.'
  exit 0
fi
if (( $# != 1 )); then echo 'ArduinoJson 7.4.3 include path required' >&2; exit 2; fi
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$here/../.." && pwd)
compiler=${CXX:-g++}
python=${PYTHON:-python3}
command -v "$compiler" >/dev/null || exit 2
command -v "$python" >/dev/null || exit 2
[[ -f $1/ArduinoJson.h ]] || { echo 'ArduinoJson unavailable' >&2; exit 2; }
include=$(cd -- "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
"$python" -B - "$repo" <<'PY'
"""Verify exact source snapshot and historical batch runner before testing."""
import hashlib
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
review = root / "review/2026-12-12"
manifest = (review / "manifest.json").read_bytes()
if hashlib.sha256(manifest).hexdigest() != "11534e7063ad0663f83d1d06d46d4b46a230235508aa7289b453e8dc076217ea":
    raise SystemExit("FAIL manifest identity")
runner = (review / "run-host-tests.sh").read_bytes()
if hashlib.sha256(runner).hexdigest() != "c882a845819f41070990cf9f46bc7f18c63fd89791164a25997f0373bef92328":
    raise SystemExit("FAIL historical runner identity")
rows = json.loads(manifest)["files"]
seen = set()
for row in rows:
    rel = Path(row["path"])
    path = root / rel
    if (rel.is_absolute() or ".." in rel.parts or rel in seen or
            path.resolve() != path or not path.is_file() or
            path.stat().st_size != row["bytes"]):
        raise SystemExit("FAIL source path or size")
    seen.add(rel)
    data = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data)
    if (hashlib.sha256(data).hexdigest() != row["sha256"] or
            blob.hexdigest() != row["blob"]):
        raise SystemExit("FAIL source identity")
if len(seen) != 33:
    raise SystemExit("FAIL inventory count")
print("PASS pinned manifest, runner and 33 source blobs")
PY
if ! printf '%s\n' '#include <ArduinoJson/version.hpp>' \
  'static_assert(ARDUINOJSON_VERSION_MAJOR == 7 && ARDUINOJSON_VERSION_MINOR == 4 && ARDUINOJSON_VERSION_REVISION == 3);' |
  "$compiler" -std=c++17 -isystem "$include" -x c++ -fsyntax-only -; then
  echo 'ArduinoJson 7.4.3 required' >&2
  exit 2
fi
bash "$here/run-host-tests.sh" "$include" | tee "$work/batch.log"
grep -qx 'SUMMARY passed=9 failed=0 skipped=0' "$work/batch.log"
"$python" -B "$here/first-stage481-shelly-parser-identity-review-v3/run.py" "$include" | tee "$work/parser.log"
grep -qx 'SUMMARY 30/30 PASS' "$work/parser.log"
printf '%s\n' 'SUMMARY fixtures=10 checks=273 failed=0 skipped=0'
