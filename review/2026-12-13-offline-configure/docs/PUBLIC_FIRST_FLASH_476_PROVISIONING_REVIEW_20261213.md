# Public First Flash .476 — provisioning review V1

The exact selected captive portal sources were inspected. Its active GET handler has config.json and wifisave routes; the Wi-Fi-only loader and gzip/Brotli assets passed the existing static tests in normal/optimized Python, with 10 resource negatives and 6 loader negatives per run. No firmware upload route found in the scoped loader/asset review. This is not a live network endpoint test.

Installed ESPHome 2026.11.0 provisioning, Wi-Fi and Improv Serial sources were compared to their GitHub blobs. Wi-Fi gates fallback AP/portal reopening on closed state. The manager closes on timeout while unprovisioned, uses RAM-only state and stops tracking when provisioned. Serial Wi-Fi settings RPC and Wi-Fi credential persistence do not directly check that closed state. The selected portal defers saving credentials without a second closure check. These are source-level findings, not a reproduced runtime race. An open, unencrypted initial AP and HTTP GET credential submission also require a trusted setup environment; do not advertise it as a secure transport.

## Policy review

A separate C++17 host model compares a bounded policy (all mutations close at deadline or successful provisioning) and a physical-recovery policy (portal closes, wired recovery remains). Both enforce admission and session identity again at commit. 21/21 cases pass normally and with fatal ASan/UBSan. The model intentionally treats the deadline as exclusive; upstream timer comparison and callback scheduling must be reconciled in integration. Neither policy is adopted. A model input representing physical access is not a hardware authentication mechanism. The actual implementation needs transport-level policy, cancellation of pending operations and race-safe commit handling; preserving USB recovery is a release requirement. A reboot reopens an unprovisioned window in the model.

Do not run codegen for a release candidate on the assumption that all provisioning transports are closed. Continue independent font and dependency provenance work; target integration remains gated. No device, production YAML, installed package, or GitHub changes.

Audit receipt SHA256 042b6745b1a7efde01fc308b9385930e7d0dedf5540d54b959265d22fcec2c79
Model receipt SHA256 e2c5e8d7a9f6c53adf1020a3d55175cffad4d8bae6cddf0c4f503750b6c50d19
