# Public First Flash .476 — minimal host runtime and workspace qualification

Local ELF review: 171 SDK/Python x86-64 ELF candidates, 197 distinct ldd probes including utilities, 67 selected host files/18630592 bytes. Exact source hashes, sizes and modes retained; private dereferenced file copies replace broad /usr mount. Optional Tkinter reports unresolved Tcl/Tk libraries; no GUI execution intended, full configure execution closure not established.

Minimal runtime V1 utility failure, V2 diagnostic identified git requires /dev/null read/write, V3 admits only /dev/null and read-only /dev/urandom. New PID namespace read-only proc, loopback only, UID 65534, read-only SDK and root. Version-only CMake/Ninja/Xtensa, Python manager imports, shell/Git/AWK checks pass. Real tmpfs byte and inode exhaustion at 64 MiB/4096 tested with ENOSPC and cleanup/recovery; no actual configure capacity claim. No actual compiler probes.

Native direct StorageClient in network namespace validates exact ArduinoJson 7.4.3, mDNS 1.15.0 and LVGL 9.6.0 file URLs within local mirror. Both archive and CHECKSUMS hashes match prior inventory, wrong version and absent package rejected. MultiStorageClient may fall back to registry on local misses; environment local storage URL alone is not an offline guarantee. Full solver, conditional closure, restricted fallback and actual workspace remain open.

All 67 host files, 487 projection files and V3 evidence rechecked. Next qualify larger executable disposable workspace, exact offline mirror/solver policy, process/death/log controls and configure-only approval plan. No target configure, compile, OTA or publication.

## Evidence
- sdk-boundary-readback-20261213-v1: 4dc11ae9195803d7b0bae08a57265905f3e9ce651cb8781236d7e0891e7abf78
- host-runtime-review-20261213-v1: f1c10c5a2aa8347a0b4543535a36e17cef80767e0b0c477ecc15b849c8f044dc
- minimal-host-runtime-fixture-20261213-v1: f6cfb78f5037c08f2bf8b4b88e4690464d191e76ac747c1c4cc39064ee979a95
- minimal-host-runtime-fixture-20261213-v2: a6b88aff73b746f9a72b887c17807003bd808f5df0a930d9816f1c9c79fff997
- minimal-host-runtime-fixture-20261213-v3: e13f98e86e61e6656c4e9dc7c5fe8c0d5fba2ac3fa8e5141d547e66c93f1730c
- local-mirror-client-20261213-v1: 78357f72a370955dc98928f0921c33a16ae725322dca701c934c3a7828aac569
- Review: 228129668a25d284e9164bc1be76205e0492ebf57fc216cb2dd4e70f6746b4f5
