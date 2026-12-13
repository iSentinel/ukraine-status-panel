# Public First Flash .476 — portal commit guard review V1

Hash-pinned review copies of the selected portal C++/header and installed provisioning header implement an atomic odd/even session generation and a main-loop recheck of the deadline, closed/provisioned state and current connectivity before credential persistence. A missing manager fails closed when provisioning is enabled. Start/end idempotence is tested; ESP32 replies 202 for queued work and the handler no longer logs SSID/password. Physical Improv Serial recovery is intentionally unchanged.

The original extracted handler with a mock deferred queue performs one write after closure. Patched extracted methods pass 20/20 cases normally and with fatal ASan/UBSan. The harness is not a real transport, scheduler, NVS, concurrency or full ESPHome compilation test. Existing open AP/plaintext GET, concurrent queued requests, request entry after session turnover, exact target timing and uint32 generation wrap require further review. No authentication claim.

The isolated profile adds a local provisioning override to the reviewed ESPHome 2026.11.0 component group and uses the patched portal. Explicit dependency inventory 485 files across 22 components, no omissions or matches to nine exact private-value needles. Board contract PASS. Offline ESPHome 2026.11.0 config --no-defaults exit 0 in a new network namespace and temporary HOME, same pinned font cache, no secrets file. Diagnostic counts {'INFO': 6, 'WARNING': 2}. Only candidate YAML, five overlay files, receipts and logs retained; temporary workspace removed. No codegen, target compilation, device action or publication.

Host review SHA256 44ede9e885643435793eb1ee14a0e7e86b65f495f3e1dd754f00a93c951e0c4c
Overlay config receipt SHA256 9409c214728e4750b2f74914ed8e1d113c037c5c84d578fb4e1ce9902952ab90
Candidate SHA256 714ba9bb80eca214fa5faa990c50df083286e9e7464c2fb5ad59ec13a661a5a7

Next: qualify codegen admission, component ABI and scheduler/transport concurrency semantics, add upstream provenance/license notices for override; separate generated-code, target compilation and physical gates. Do not treat config validation as C++ compilation or a finished security qualification.
