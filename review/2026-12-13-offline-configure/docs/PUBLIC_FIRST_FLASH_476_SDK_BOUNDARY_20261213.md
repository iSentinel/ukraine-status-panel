# Public First Flash .476 — SDK inventory and execution boundary

Inventory of six retained local trees (ESP-IDF 5.5.6, tools, IDF venv, CPython 3.12.12, root managed lock, component mirror): 48993 regular files / 2405981717 bytes, 1077 symlinks. All symlink targets resolve inside their root except three IDF venv Python links to the explicitly inventoried CPython tree. SHA256, size and mode recorded; no independent archive provenance claim.

Boundary V1 failed Python entropy initialization without /dev/urandom. V2 allowed only read-only /dev/urandom; Python and read-only checks passed but Xtensa wrapper --version exited 101. V3 adds a read-only proc mount in a fresh PID namespace (hidepid=2, initial numeric PID only 1); CMake 3.30.2, Ninja 1.12.1, Xtensa GCC 14.2.0 version calls and Python manager imports PASS. UID 65534, read-only root/input mounts, network namespace loopback only, no host project or sysfs, 64 MiB/4096-inode tmpfs. No compiler probes, target compile or project configure. Read-only /usr remains broad host input, proc exposes some global kernel metadata; this is not a minimal fully pinned execution closure.

Post-test inventory compares all rows byte-for-byte; SDK roots unchanged, 487 projected sources and approved V3 evidence rechecked. Next: bound and inventory host runtime, qualify writable configure workspace and process/death/log controls, check offline mirror restriction and prepare explicit configure-only admission. No OTA or publication.

## Evidence
- public-first-flash-476-sdk-inventory-20261213-v1: f60a2e488512701112e96674cc936a8d86b9faee81a1f5e100c48b1dae05742d
- public-first-flash-476-sdk-boundary-fixture-20261213-v1: 7f413ed792bf5a3c191837d83335a3019c8ee446993fc87abe166a8db440c228
- public-first-flash-476-sdk-boundary-fixture-20261213-v2: 94618e0b47d07a245358625c2d1f889add97abd230b8a37075e4dfe9ba2b85f0
- public-first-flash-476-sdk-boundary-fixture-20261213-v3: b94c93eb6447f7588db8258cffffd78200ceab79af4dab97aa5dc03641f68356
- public-first-flash-476-build-readiness-review-20261213-v1: ffb57097663703d5803eeb4c1bd7c0c88b3947dd675323aad79c2fd4bdc4a7f5
- Readback: 4dc11ae9195803d7b0bae08a57265905f3e9ce651cb8781236d7e0891e7abf78
