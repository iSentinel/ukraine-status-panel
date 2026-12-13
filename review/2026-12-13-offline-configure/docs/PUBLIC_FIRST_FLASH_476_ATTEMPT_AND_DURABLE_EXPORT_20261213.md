# Public First Flash .476 — single-attempt and durable export review

Existing hash-identified codegen478_runner and entrypoint_recovery_io primitives were exercised only with synthetic commands. Normal and optimized Python passed terminal success/failure, replay denial, tampered log, 4096-byte log limit, timeout with same-process-group child, claimed and staged states, and cooperative lock contention. No previous approval transferred. Controller death and escape from process group remain open.

The prior review exporter was interrupted after its first copied file (exit 79); INTENT and one file remained, RESULT absent, replay denied without changing bytes. The durable successor uses directory fsync and existing exclusive staged publication primitives for INTENT and RESULT. Synthetic normal, after-copy exit 79, and staged-result exit 80 cases passed; all replay attempts rejected with unchanged partial or complete files. This is process interruption, not power-loss certification. No actual firmware source or output involved.

PID namespace capability probe: PASS. This does not prove descendant containment or controller-death recovery. Next: qualify a fixed synthetic launcher with PID namespace, child exit/reconciliation, bounded process capture and durable export; then actual profile staging and fresh approval gate. No actual codegen, build, OTA, or publication.

## Evidence
- attempt-fixtures-20261213-v1/receipt.json: 54535affc56d9e0c06cdf2d576d791288c16c00219e3c10012f9c7c1b13dbfc3
- export-interruption-20261213-v1/receipt.json: 5818adcbe472b631d354aa8b8b1eff8874c46e27eb0ec2634380a34818991d46
- durable-export-review-20261213-v1/receipt.json: 283e570fb2af3d11d593e90b10f220d9ad0f4f6d040d8c2f41d356132a6e74de
- pid-namespace-preflight-20261213-v1/receipt.json: ddd881905219451f22002df46116e2dc2c2b52e5d77342303af153cd7dc6d096
