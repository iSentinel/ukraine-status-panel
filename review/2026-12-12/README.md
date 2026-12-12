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
