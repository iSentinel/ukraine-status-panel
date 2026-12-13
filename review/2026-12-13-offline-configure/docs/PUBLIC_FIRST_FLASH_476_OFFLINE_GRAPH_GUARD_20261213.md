# Public First Flash .476 — actual config module inventory and guarded offline graph

Actual configuration-only validation used the pinned V2 guest validation path, without running to_code tasks or writer: 77 configured domains, 188 imported component Python modules, 25 static library registration sites. ESP-IDF true, Arduino false. No API/noise module or configured audio/speaker. RTTTL uses output, explicit esphome libraries and framework.components empty, platformio_options empty. Static review predicts one registry library improv/Improv 1.2.7 and three managed components ArduinoJson 7.4.3, LVGL 9.6.0, mDNS 1.15.0; not a runtime graph proof. Model salt cab1e2fd, native cache dir 27d6bb9d matches retained cache.

Synthetic historical six-managed graph PASS with native salt 2aa96d2a and cache 3d1a97f4, 122 files/797306 bytes. Fresh metadata emitted from five upstream-verified files and a synthetic local extraction marker, not an original archive.

Reusable resolver prototype guards the ESP32 generate_idf_components boundary, checking exact library tuple, managed names/versions/sources, no extra lib_ignore, expected salt, pinned metadata and five source bytes. It preserves native version resolution, denies unknown registry packages and git/local/network/forced downloads. Synthetic three-managed model PASS, seven graph negatives rejected (missing/extra/wrong version library, missing managed set, lib_ignore, wrong managed version/path), native graph guard observed, 122 files/796930 bytes exported, all hashes independently verified. Actual runtime graph remains unobserved. The retained metadata and source subset are not original archive verification. No IDF component manager execution.

Next: integrate exact resolver and portable export in separate V3 controller, strengthen duplicate-key/manifest closure and post-export audit, qualify controller and request fresh approval. V2 evidence unchanged, no actual retry or compile, OTA, publication.

## Evidence
- actual-config-library-inventory-20261213-v1: b270361079b4b8d0a7553afac43997530da4972962adf3548771ef6f563bbec9
- salted-improv-synthetic-20261213-v1: bdc123c56c29f5710646c811351daed3ee04511be322d2b4ae1169679d8870d4
- guarded-improv-graph-synthetic-20261213-v1: 7dfa6ce8f22cbda844de76dba1f8e9f3eb61ba43b0768a8017bb23bdb088a4f8
- registry-blocker-review-20261213-v1: 577027e832dad46a9a45f01d0f16d715abce09a234dedf3fbb8fac4188e90153
