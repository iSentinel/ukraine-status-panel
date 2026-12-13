# Public First Flash .476 — PID containment, integrated synthetic runner and isolated configuration

PID namespace capability PASS. First synthetic death fixture failed because os.pidfd_open is unavailable; V2 uses a controller-owned Popen child and signal handler. Wrapper death and controller death tests PASS, pipe EOF and delayed escaped-session canary absent. These are synthetic fixtures, not exhaustive process enumeration or power-loss qualification.

Integrated one-shot runner uses exact prior runtime/export/journal inputs, parent-death signal, nested PID namespaces, read-only non-root guest, network isolation, tmpfs 256 MiB/16384 inodes, bounded log and durable export. Synthetic only-generate EXIT_OK, 114 files/772100 bytes independent readback, replay denied. Compared with prior synthetic output: 112 byte-identical, two differences solely build_time/build_time_str and their generated C++ equivalents; no file-set change.

The actual public V2 profile was staged with 485 exact explicit inputs and four pinned font cache files, without secrets or active source mounts. Config --no-defaults passed in the minimal read-only runtime, PID1 UID65534, network isolated. No actual C++ generation or compilation. Diagnostics 9 INFO/8 WARNING, categories {'font/cache': 6, 'provisioning': 1, 'other': 1} versus prior {'provisioning': 1, 'other': 1}. Warnings require disposition before real codegen admission.

Next: classify warning details and transitive generation inputs; prepare fixed actual-profile launcher and hash-bound plan with independent approval gate. No approval transferred, no hardware or production changes.

## Evidence
- pid-death-fixtures-20261213-v1: 806ece748b0d316ae0903267f34d01fdbe6385c7dc023c35cbc9ebb575d3dce1
- pid-death-fixtures-20261213-v2: ab18b7376ff9c1c2e0d11f4ba66cfe4916ff1d1ea2ca5ae9c9a58969141cc9b9
- integrated-synthetic-runner-20261213-v1: d94c59e88474ea1c556ef26d7a7156f558f7cea53a9b5446c258ac968d2f4b7d
- integrated-synthetic-readback-20261213-v1: a56a3ed7efac5226371f8e45787bc0c45bc64b18afb583ee8cb0ef73d98181ba
- full-profile-isolated-config-20261213-v1: 9c0892fd20a19514607edb563cfdbe48deb12cc6c3be6d6204ab686100122619
