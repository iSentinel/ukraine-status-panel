#!/usr/bin/env bash
# Offline host fixtures only. Never builds or flashes the ESP32 target.
set -euo pipefail
if [[ ${1:-} == -h || ${1:-} == --help ]]; then
  printf '%s\n' 'Usage: run-host-tests.sh [ArduinoJson 7.4.3 include directory]' 'Without ArduinoJson, the diagnostic status test is skipped and exit status is 2.' 'Exit: 0 all supported fixtures pass; 1 failure; 2 incomplete.'
  exit 0
fi
if (( $# > 1 )); then echo 'Too many arguments' >&2; exit 2; fi
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
compiler=${CXX:-g++}
command -v "$compiler" >/dev/null || { echo 'C++ compiler missing' >&2; exit 2; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
flags=(-std=c++17 -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie -pthread)
includes=(-I "$root/support" -I "$root/svitlobot-shelly-power-policy-v1" -I "$root/svitlobot-shelly-observation-adapter-v2" -I "$root/svitlobot-delivery-gate-review-v1" -I "$root/svitlobot-coordinator-recovery-review-v2")
passed=0; failed=0; skipped=0
run() {
  local name=$1 fixture=$2 expected=$3 actual
  shift 3
  : > "$work/stdout"; : > "$work/stderr"
  if "$compiler" "${flags[@]}" "${includes[@]}" -I "$root/$name" "$@" "$root/$name/$fixture" -o "$work/test" &&
     "$work/test" > "$work/stdout" 2> "$work/stderr"; then
    actual=$(grep -c '^PASS ' "$work/stdout" || true)
    if [[ $actual == "$expected" && ! -s "$work/stderr" ]]; then
      printf 'PASS %s (%s checks)\n' "$name" "$actual"
      passed=$((passed+1)); return 0
    fi
  fi
  printf 'FAIL %s\n' "$name" >&2
  [[ ! -f "$work/stdout" ]] || cat "$work/stdout" >&2
  [[ ! -f "$work/stderr" ]] || cat "$work/stderr" >&2
  failed=$((failed+1)); return 0
}
run first-stage481-shelly-text-review-v1 fixture.cpp 14
run svitlobot-shelly-power-policy-v1 test.cpp 25
run svitlobot-shelly-observation-adapter-v2 test.cpp 36
run svitlobot-shelly-publication-review-v1 fixture.cpp 19
cp -- "$root/svitlobot-shelly-transport-review-v1/sdk-error-macros.h" "$work/esp_http_client.h"
run svitlobot-shelly-transport-review-v1 test.cpp 24 -I "$work"
run svitlobot-delivery-gate-review-v1 test.cpp 29
run svitlobot-coordinator-recovery-review-v2 test.cpp 43
run svitlobot-worker-handoff-review-v1 test.cpp 31
if [[ $# == 1 && -f $1/ArduinoJson.h ]]; then
  run svitlobot-channel-status-review-v1 test.cpp 22 -Wno-error=maybe-uninitialized -isystem "$1"
else
  echo 'SKIP svitlobot-channel-status-review-v1 (ArduinoJson 7.4.3 include directory required)'
  skipped=$((skipped+1))
fi
printf 'SUMMARY passed=%d failed=%d skipped=%d\n' "$passed" "$failed" "$skipped"
if (( failed )); then exit 1; fi
if (( skipped )); then exit 2; fi
