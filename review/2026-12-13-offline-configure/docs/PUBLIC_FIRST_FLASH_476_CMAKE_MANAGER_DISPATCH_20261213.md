# Public First Flash .476 — CMake component manager dispatch fixture

ESP-IDF build.cmake and component.cmake invoke python -m idf_component_manager.prepare_components for prepare_dependencies and inject_requirements, interface 4. Private executable dispatcher installs a local-only MultiStorageClient, restricts package names and requests to file URLs inside pinned mirror, disables redirects, then runs native module. Other Python calls pass through. Network namespace independently contains network access. No SDK patch.

CMake script-mode execute_process explicitly invokes dispatcher. Synthetic ArduinoJson 7.4.3 native prepare_dependencies exit 0, archive and checksums staged, exact lock hash verified. Root IDF lock created in writable /work/idf-tools. Unknown package rejected, CMake exit 1. Both children logged policy activation. Executable 512 MiB/32768 inode workspace. Actual ESP-IDF Python selection, inject_requirements, exact lock closure and configure controller remain open. No actual configure, compiler probes or build.

SDK 48993 files, host 67 files, projection 487 files and V3 evidence rechecked unchanged.

## Evidence
- native-solver-workspace-readback-20261213-v1: 199de7f6d67228488054cf062de6a1a791e47bd9b7d5ac1c847621aab775fd3d
- cmake-manager-dispatch-fixture-20261213-v1: 37cb05667530787983772520e547e9bb7bc1ecfdb35ca00668a0f574939b52bf
- sdk-inventory-20261213-v1: f60a2e488512701112e96674cc936a8d86b9faee81a1f5e100c48b1dae05742d
- host-runtime-review-20261213-v1: f1c10c5a2aa8347a0b4543535a36e17cef80767e0b0c477ecc15b849c8f044dc
- build-projection-20261213-v1: 9e04117acff1fdc993bc649cc09761c90b408568c3eb9043b4691850e091b47c
- Readback: 1762bae2d5da2a42cd9e86b2eb58d3421d4a2eb265d11a5bd040f6c01350ea8c
