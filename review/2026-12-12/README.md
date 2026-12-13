# Review snapshot — 2026-12-12

This branch preserves exact independently tested review sources and their synthetic fixtures, plus the current optional-sensor diagnostic and test. It is based on the existing public main. It is not a firmware release, and does not replace the working firmware configuration.

## Scope and limits

- Shelly parser V2, publication metadata, transport classification, observation adapter V2, power policy, delivery gate, diagnostic channel status, recovery coordinator V2 and worker handoff V1.
- Optional SHT4x evidence contract and typed Python test.
- The isolated C++ tests use their corresponding headers, support/shelly_status465.h and, where relevant, ArduinoJson 7.4.3 or the retained SDK error macro shim. The Shelly component copies are not standalone ESP-IDF builds. No live service credentials, device configuration, binaries or logs are included.
- Host-only qualification; HTTP client integration, actual ESP32 generation, target RAM, NVS, USB identification and hardware acceptance remain open. The current running firmware is not represented by these prototypes. No automatic flash or deployment intended.
- Full source synchronization remains incomplete. The working tree is much larger and requires a separate confidentiality and dependency audit. Public main is unchanged.

## Reproduction

Run the optional sensor test with the QA Python environment: `python -B tests/panel-optional-sensors-readonly-native.py` and again with `-O`. For each isolated C++ fixture use C++17 and the corresponding review include directories; host checks previously used ASan/UBSan, `-fno-sanitize-recover=all -no-pie`, and `-pthread` for the handoff. Consult `manifest.json` for exact source hashes. These are retained review materials, not a target build recipe.

## Batch host runner

From the repository root, run `bash review/2026-12-12/run-host-tests.sh /path/to/ArduinoJson-7.4.3/src`. The runner covers nine retained fixtures (243 assertions), including the Shelly phase text review, using fatal ASan/UBSan and a temporary directory. Exit 2 indicates an unavailable ArduinoJson dependency, exit 1 a failed fixture, and exit 0 all nine passing. Supply ArduinoJson 7.4.3; the runner checks header presence, not version. The batch itself still excludes the separately runnable parser V3 fixture.

On December 12 the exact eight-fixture GitHub runner passed 229/229 host assertions with the pinned source blobs. The expanded nine-fixture runner passed 243/243 on the same server, with zero failed or skipped fixtures. GCC emitted dependency warnings (`-Wmaybe-uninitialized`) inside ArduinoJson 7.4.3; no runtime sanitizer errors were reported. This is host-only evidence, not ESP32 integration or hardware acceptance.

## Separate Shelly identity parser V3

Run `python3 review/2026-12-12/first-stage481-shelly-parser-identity-review-v3/run.py /path/to/ArduinoJson-7.4.3/src`. The exact V2 parser passed 26 checks but failed the added embedded-NUL model suffix check. V3 uses length-aware model comparison and passed 30/30 with fatal ASan/UBSan. The runner extracts the real parser and EmPhase structure, pins ArduinoJson version, checks counts and cleans temporary files. The shim is host-only; no full ESPHome JSON integration or target qualification. The nine-fixture batch and separate V3 test are distinct, not a new combined batch run.

## Combined pinned host runner V2 (December 13)

Run `bash review/2026-12-12/run-host-tests-v2.sh /path/to/ArduinoJson-7.4.3/src`. The wrapper pins the existing manifest and historical runner by SHA256, verifies all 33 source identities (size, SHA256 and Git blob SHA), and checks ArduinoJson 7.4.3 before running either test group. Both groups passed in a clean snapshot of commit `9a7166644ffff44545f05b1719e4c1b71f0af9e1`: 10 fixtures, 273 checks, no failed or skipped fixtures. Four negative cases (missing argument, absent dependency, wrong version, altered manifest), Bash syntax and help also passed. Existing ArduinoJson compiler warnings remain; no runtime sanitizer errors were observed. The wrapper intentionally leaves the historical source manifest unchanged. Host-only qualification; no target build, live device or OTA. Exit 0 means all ten fixtures pass; 1 means an integrity or test failure; 2 means missing/wrong dependency.
