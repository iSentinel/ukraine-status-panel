# Public First Flash .476 — native modeled solver and bounded workspace

Minimal 67-file host runtime and pinned SDK used in a new isolated guest, UID 65534, read-only input roots, private mount/net/PID namespaces. An executable 512 MiB/32768-inode tmpfs stages 487 projection files and unpacks 6830 previously verified archive members. Sample occupancy 221437952 bytes/8042 inodes; shell exec fixture PASS. No CMake configure, compiler probes, firmware compile or BIN. Actual configure capacity remains unmeasured.

Native Espressif VersionSolver with process-local factory restricted to three allowed packages, local mirror only and explicit modeled Kconfig values (FreeType/JPEG/PNG/LZ4 disabled) plus CI_TESTING_IDF_VERSION=5.5.6. Baseline solved ArduinoJson 7.4.3, mDNS 1.15.0, LVGL 9.6.0, IDF 5.5.6 and local Improv (solver version wildcard, upstream source pinned independently). All three registry component hashes equal retained lock hashes. Four conditional enablement negatives reject unplanned packages without registry fallback. No actual Kconfig evaluation; factory replacement must be integrated across CMake subprocess boundary before approval.

All 48993 SDK regular files, link/directory inventory, 487 projection files and V3 evidence rechecked unchanged. Next: review component manager entrypoint and configure-only process contract, pin offline policy across subprocesses, qualify journal and bounded output, prepare exact separate approval. No target compilation, OTA or publication.

## Evidence
- host-runtime-and-workspace-review-20261213-v1: 228129668a25d284e9164bc1be76205e0492ebf57fc216cb2dd4e70f6746b4f5
- native-solver-workspace-model-20261213-v1: e7cdb568d67e9f0738e991c446925f7dafea75a8ad0030aaa409ddac1487aff7
- managed-cache-review-20261213-v1: 327fec5f70affed2404f9504d42ed22f0e9d78cf0b75046fc242b29ab2d73cc6
- sdk-inventory-20261213-v1: f60a2e488512701112e96674cc936a8d86b9faee81a1f5e100c48b1dae05742d
- build-projection-20261213-v1: 9e04117acff1fdc993bc649cc09761c90b408568c3eb9043b4691850e091b47c
- Readback: 199de7f6d67228488054cf062de6a1a791e47bd9b7d5ac1c847621aab775fd3d
