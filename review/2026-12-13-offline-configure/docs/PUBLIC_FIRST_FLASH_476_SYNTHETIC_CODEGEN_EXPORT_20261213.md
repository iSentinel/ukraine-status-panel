# Public First Flash .476 — isolated runtime fixtures and synthetic generation/export

The reusable pinned staging fixture rebuilds the minimal ESPHome 2026.11.0 runtime. Non-root positive import and restored import pass; removal of esphome.config from the temporary root is rejected. Two read-only write probes are denied, a designated output write passes. A 16 MiB/128 inode tmpfs returns ENOSPC after exactly 16 MiB and 127 regular files. No active runtime files changed.

A synthetic ESP32-S3/ESP-IDF 5.5.6 logger-only profile successfully executes compile --only-generate with a read-only root, isolated network and 256 MiB/16384 inode tmpfs. No SDK, actual panel configuration, compiler or device input staged. The first export attempt fails after generation because tmpfs remount rejects an LXC-mapped UID; retained unchanged. V2 uses a read-only bind view after the child exits. Export 114 files / 772100 bytes; independent SHA256 and size readback pass. The bind view does not make the original filesystem globally immutable. Six negative exporter cases (missing source, symlink, hardlink, compiled file, existing destination, writable source) rejected; valid control passes. Temporary fixture roots removed.

This review exporter is not yet a durable crash-recovery implementation. Full child/process-group reconciliation, bounded log capture, export interruption tests, durable single-attempt state, actual profile closure and fresh exact Owner Approval remain open. Synthetic generation does not establish code generation for the actual panel or target compilation. No actual firmware generation, full build, OTA or publication.

## Evidence
- runtime-fixtures-20261213-v1/receipt.json: 6662649770ea2dcce8fd360aebf8d95a1f3038294be5a35fa138902be3100e4d
- synthetic-generation-20261213-v1/receipt.json: e0b8779c0e2ed786285e956ccb99079afd61decb3371a99c376c2ed7f51af63b
- synthetic-export-20261213-v1/receipt.json: 8e527be97e480d4776a9c91320ed3341d631ba640b20b554c98c1b6892819e2e
- synthetic-export-20261213-v2/receipt.json: 91ceede85027683fc8eccf1319a4d8fb447b52fc203948548e63bf83a3df1729
- export-negatives-20261213-v1/receipt.json: 5b1e6f900538c0697f3782b3ba332e8eca5f32f198bc2e91b4ae0697ca2ff435
