# Public First Flash .476 — offline cache and configuration determinism

Eight CLI warnings were classified: six Google Fonts revalidation retries/fallbacks in the network namespace, one intentional AP closure warning, and one legacy SSID redaction heuristic warning. API read_config with skip_external_update and HTTP sentinel initially failed on a read-only cache because the font validator calls touch(). V3 copies four pinned fonts into bounded guest tmpfs, verifies unchanged file content, and validates with zero calls to the instrumented HTTP entrypoint. Missing TTF fails at the HTTP sentinel; restoration validates. Original cache and profile unchanged. The V3 receipt is REVIEW_REQUIRED because raw validated YAML hashes differ.

Two additional dumps show the same logger_logger_id values moved in mapping order at two locations (four diff lines), with no explicit logger_id in the input. The selected logger schema generates these IDs; the upstream strip_default_ids diagnostic output is byte-identical, SHA256 ebf062dd860d16bf46941121951f287ffb9362599ace7f40ffd9c02bc0e7e49d. Raw dump remains nonidentical; no claim of generated C++ reproducibility. strip_default_ids mutates its argument and must not be called on the real codegen configuration. Retain the actual AP closure warning; absence of the CLI redaction warning in API mode is not a redaction fix.

Static entrypoint review pins seven installed source files and records direct calls and local Python I/O import signals. Proposed actual entrypoint read_config then write_cpp, with exact expected build path under /run/data; no compile_program invocation planned. This is not a complete transitive codegen closure or executable admission. Separate actual launcher, guards, bounded capture/export and exact owner approval remain open. No real profile generation, build, OTA or publication.

## Evidence
- offline-cache-config-20261213-v2: a500f193df63899909bd362f1ec5321fdf85fca8caf94c9a502edab006ad6279
- offline-cache-config-20261213-v3: 36da5b594f4609f65db2c4ab2f4461dad0134048191e643e3077f239bdb379bf
- config-determinism-20261213-v1: 2ad27d373b752b0e8da793dbeb1ea3b59b484902153ffe332f40870d92581b8d
- portal-overlay-config-20261213-v2: 88e47071764ae92996a28cc32c28c79112337cb59227f0a1b5a87704e18a4a96
- codegen-entrypoint-static-review-20261213-v1: 260596bb4a41ca84126389e3cda432eeee77d5a961b6085c4adce1d804021675
