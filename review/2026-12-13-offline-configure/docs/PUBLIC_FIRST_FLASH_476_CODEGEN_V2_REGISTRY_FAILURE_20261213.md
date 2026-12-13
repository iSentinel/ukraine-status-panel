# Public First Flash .476 — approved private codegen V2 registry failure

Exact V2 owner authorization consumed. Gateway job job_01M9QA067Y00CVMKFDTSBW4DFB returned controller exit 2, child exit 1, journal EXIT_FAILED. Raw diagnostic SHA256 f9facd8c08ebc68fe74d2423a0a188765d122e58fb832ae49c7b9e96ca8661f4 differs from the original text baseline; canonical 23b100ca3c1fcf5f340e810bbc7a9e032e6b7421343f516fc0fd4322bcfc41f6 matches. Generation reaches write_cpp and writer.copy_src_tree, local esp32._write_idf_component_yml, generate_idf_components, convert_libraries, _resolve_registry_version. The PlatformIO registry query for improv/improv fails in the intentionally network-isolated guest. No completed export or AUDIT_RESULT. No retry.

Installed improv_base declares improv/Improv 1.2.7. Two retained converted Improv cache trees have the same manifest SHA256. Full cache inventory retained privately: {'identical': 17, 'changed': [], 'only_a': [], 'only_b': []}. Additional retained noise-c 0.1.30 and libsodium 1.10021.11 caches inventoried, not asserted to satisfy the actual profile. These are not independent archive provenance or a complete offline resolver closure.

Next: derive the exact library request graph without write_cpp, verify existing registry metadata/archive provenance and constraints, qualify an offline resolver on synthetic fixtures. Do not relax network isolation, silently select versions, reuse V2 approval or publish cached sources. Separate plan and fresh approval required for any actual generation.

Evidence receipt: 577027e832dad46a9a45f01d0f16d715abce09a234dedf3fbb8fac4188e90153

- plan.json: 7b7a3ac963d76aa6cc18a38ad8e24e6ca22dc14b927b035799394bddcf330b60
- controller.py: 95ce646e7a1b89076c4d86d76884af3da7e4187a4d82433259cd77520d2e4eeb
- attempt/INTENT: e52bdaa0121b4f6c9d769a3bcec2631259b5d4fa0b58566aaa09293e936774f2
- attempt/RESULT: e97d2dbc592af5792999febf20a4ff746d195c088f9ac6acaa744bd3dc7fa55d
- attempt/raw.log: 48a224dde06003426a19ab73a06a231082e30d1a23278756d9df4d2b50f9e4c3
