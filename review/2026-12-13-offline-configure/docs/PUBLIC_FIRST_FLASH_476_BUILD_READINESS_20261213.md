# Public First Flash .476 — build readiness static review

V3 approval consumed and immutable export verified, 487 files. Guest absolute paths occur in two files: one actual LV_CONF_PATH CMake flag, and 2745 #line directives plus 236 comment lines in main.cpp. Separate private build projection changes only CMakeLists.txt to use CMAKE_CURRENT_SOURCE_DIR/src/lv_conf.h, with original escaped quotes retained. CMake script-mode mock property call succeeds in a directory containing spaces; no project configure or target compile. 486 other files unchanged, including diagnostic paths. Original export untouched.

Exact local ArduinoJson 7.4.3 (159 files), mDNS 1.15.0 (110), LVGL 9.6.0 (6561) verified against retained historical lock, CHECKSUMS, mirror archives and native hash validator, 6830 files, only checksum/hash metadata extras. Local integrity not fresh signed provenance. Native IDF Component Manager 2.5.2 manifest parser on relocated projection recognizes three exact service dependencies and local vendor/Improv. No solve or downloads. LVGL optional dependencies remain configure-time qualification; historical defaults disable FreeType, JPEG Turbo, PNG, LZ4, but no final Kconfig evaluation.

ESP-IDF v5.5.6, Xtensa GCC 14.2.0, CMake 3.30.2, Ninja 1.12.1, esptool 4.12.0 found locally. Selected entrypoints hashed, full toolchain/SDK closure not verified. Board skill confirms ESP32-S3 N16R8, 16 MiB flash, octal PSRAM 80 MHz. Native CSV partition parser verifies exact offsets and flash bound; 8 MiB and overlap negatives reject. App slots each 0x7C0000 (8126464 bytes), NVS ends at 0x1000000. No binary emitted or hardware change.

Next: pin full local runtime/SDK and mirror closure, account for conditional managed dependencies, qualify isolated disposable configuration workspace and prepare separate exact configure-only admission (compiler probes may run; no target build), then separate compile plan. No production build/OTA/publication.

## Evidence
- actual-codegen-v3-readback-20261213-v1: 08ffee40cf7453d35025514af2b650ef4393fb7fd68fd0e070244cc3eba20fe4
- managed-cache-review-20261213-v1: 327fec5f70affed2404f9504d42ed22f0e9d78cf0b75046fc242b29ab2d73cc6
- build-projection-20261213-v1: 9e04117acff1fdc993bc649cc09761c90b408568c3eb9043b4691850e091b47c
- native-partition-review-20261213-v1: 05467e19650345cb38f24caa16177728bad3bfa2d1551e90bd37a79fa293fd9c
- native-manifest-review-20261213-v1: 715409d371fdd08ba9293bcd6639072fc6465e707e75e285bcf47f6e5ad5e51a
- Build readiness review: ffb57097663703d5803eeb4c1bd7c0c88b3947dd675323aad79c2fd4bdc4a7f5
