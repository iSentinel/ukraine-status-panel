# Public First Flash .476 — native requirements injection and lock model audit

Synthetic CMake script-mode fixtures call the unchanged dispatcher and native prepare_dependencies/inject_requirements in the same CMake process. V1 failed because the synthetic __COMPONENT_SOURCE property omitted literal quotes; V2 native calls succeeded but the test incorrectly expected public requirements. V3 tests both default private and explicit public dependencies, with correct PRIV_REQUIRES/MANAGED_PRIV_REQUIRES and REQUIRES/MANAGED_REQUIRES, no leakage to other scope, exact ArduinoJson version/hash and consumed component list. Two cases, four dispatcher activations, PASS. No SDK patch. Actual ESP-IDF build.cmake __build_init accepts -DPYTHON=, but full project selection still untested.

Lock model audit uses historical exact service rows checked against native solver version/hash evidence. Unique-key YAML, target, manifest hash, exact direct/total graph, service rows including conditional rules, IDF version, local component path checked. 13 tests, 11 negatives rejected. Lock fixture assembled by hand; native complete lock serialization including local entry and expected manifest hash still needs verification. This is not actual configure evidence.

67 host files, 487 projection files and approved V3 evidence rechecked. Prior full SDK inventory retained, not rehashed in this checkpoint. Next: serialize full native modeled solver lock, reconcile actual schema, integrate dispatcher selection and configure-only controller with bounded journal. No actual configure, compilation, OTA or publication.

## Evidence
- cmake-manager-dispatch-readback-20261213-v1: 1762bae2d5da2a42cd9e86b2eb58d3421d4a2eb265d11a5bd040f6c01350ea8c
- cmake-manager-injection-fixture-20261213-v1: 90203760161870ff6189fb6145283a07fef5b4ff6178280f219293b87fd41765
- cmake-manager-injection-fixture-20261213-v2: 5cd6481a96b1578789ce4ff1afe5fb309e75a996f1fe24100846853ac5f26012
- cmake-manager-injection-fixture-20261213-v3: f622dea38ba7066e3fa632161461eab402a2ef7be929ceb3a06322bd52930dee
- configure-lock-audit-model-20261213-v1: 1bca4f0c9a2092104728e5bb12904899f225e2b12102ba11a57b713908a5c6e8
- native-solver-workspace-readback-20261213-v1: 199de7f6d67228488054cf062de6a1a791e47bd9b7d5ac1c847621aab775fd3d
- Review: 1ae04e5d11cb11f654b9dc38aab209c5d48f6b535ecab575a4d468e1c8a641aa
