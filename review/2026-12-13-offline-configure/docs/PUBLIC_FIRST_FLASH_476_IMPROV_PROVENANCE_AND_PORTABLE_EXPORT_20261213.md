# Public First Flash .476 — Improv provenance and portable synthetic export

The five retained Improv 1.2.7 source, manifest, license and README files match public GitHub commit 8e87b560bd5dd7de296847538ea11edb70401d65 byte for byte. Original PlatformIO archive remains unavailable; no claim of full archive or signed provenance.

Synthetic ESP32-S3 profile explicitly requesting Improv 1.2.7 uses native offline resolution and write_cpp, then includes a selected component copy in the generated tree. Durable export 122 files / 796569 bytes, independent manifest readback. V1 relative override used lower-case directory improv; Espressif manifest documentation requires matching component name. V2 relocates a separate copy to vendor/Improv and uses ../vendor/Improv from src/idf_component.yml. Moved and restored tree pass; seven negative cases reject absolute, wrong-case, escaping and missing paths, extra override, source drift and symlink. All non-manifest bytes unchanged after relocation; original V1 retained. This is path-level qualification, not execution of the IDF component manager. Validator does not reject all duplicate YAML keys. Reference: https://docs.espressif.com/projects/idf-component-manager/en/latest/reference/manifest_file.html

Historical managed-component model salt 2aa96d2a, candidate cache directory 3d1a97f4, unsalted 8855ff56. Not actual runtime graph; must verify exact current request set and cache salt before V3. V2 approved failed attempt unchanged, no retry, real generation, compile, OTA or publication.

## Evidence
- improv-upstream-review-20261213-v1: 3cba2263bcd2ed5d54964f60616bb70ff968a88da2fac39dbdd4194c1e896fe4
- offline-improv-portable-synthetic-20261213-v1: 7be572e7160a3e32f8287f4110990346ed7226fe4eadb0e56137b0581ec2cd15
- portable-improv-override-20261213-v2: 532d5c528d574175f2b2a80c8981f777d9a6ce8044bb0478d3c4a94642c78464
- registry-blocker-review-20261213-v1: 577027e832dad46a9a45f01d0f16d715abce09a234dedf3fbb8fac4188e90153
- improv-cache-salt-review-20261213-v1: e669b489777a127be2bf80caf3d4320ba36a624f115c172432630eb1c3fc12fc
