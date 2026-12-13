# Public First Flash .476 — concurrency V2 and codegen admission review

The extracted V1 handler admitted two pending writes before the mock queue drained. V2 admits one pending callback globally using an atomic flag and rejects another with HTTP 409. SSID/PSK length and embedded NUL checks precede admission. A previous session retains its reservation until its callback exits; it cannot release a newer reservation. The existing main-loop commit checks and USB recovery are unchanged. 35/35 checks in ten normal and ten fatal ASan/UBSan runs (700 checks), including a 32-thread host case: one queued and 31 rejected. No real ESPHome scheduler/HTTP concurrency test, TSan or target compilation. If a callback is discarded without execution, the reservation stays blocked until reboot. No exactly-once guarantee over an entire provisioning session.

Offline V2 configuration validated using the exact previous 485-file closure, only two inputs changed, 22 components, zero matches to nine existing credential needles, board contract PASS and ESPHome 2026.11.0 exit 0. No code generation or live changes.

The existing .478 runner is hard-bound to ESPHome 2026.11.1 and its original approved plan. A separate .476 design-only admission plan records 485/485 exact inputs, current lock and disk checks, proposed 256 MiB/16384 inode output limit, 4 MiB logs, 180 s and one attempt. No attempt reserved and no approval imported. A full runtime closure, qualified isolated launcher and export/journal controls are still required. Installed ESPHome MIT license matches the retained copy; exact component lineage and notice obligations are open. Python 3.13.5 metadata inventory contains 83 distributions and RECORD identities; payload, stdlib and shared-library verification remain open. The first checkpoint write was rejected by an incorrect manually transcribed receipt pin before any write; corrected against the observed job output.

## Evidence
- portal-concurrency-review-20261213-v2/receipt.json: d3b3a4f95cc9a2bf8bc9125982e770b5a2431a6d24afbba587af0c45ca7cd941
- portal-overlay-config-20261213-v2/receipt.json: 88e47071764ae92996a28cc32c28c79112337cb59227f0a1b5a87704e18a4a96
- codegen-admission-review-20261213-v1/plan.json: 3ebbd9d7ebf6e1439c896933b8b862a1c274fbdbf1a044209f149e9fe087ec3a
- runtime-inventory-20261213-v1/receipt.json: 129450e6d2e2a5c435b445eee3910c1894881797171b708bd5dc0b212005d69f
