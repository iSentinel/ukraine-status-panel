# Public First Flash .476 — offline config validation V1

The original credential scan failed because the historical firmware secrets path is a symlink; the bounded auditor intentionally rejects final symlinks. Verified its existing canonical regular-file target, retained O_NOFOLLOW, and reran the existing auditor: 1 YAML, 9 needles, zero matches. No secret values or labels exported.

Staged exact .476 explicit inputs in a fresh temporary tree, applied the review projection, and inventoried 482 selected files across 21 local components. All present; no omissions; no exact secret matches across all selected files. External font scheme gfonts remains. This is not a complete transitive codegen closure or comprehensive confidentiality audit.

ESPHome 2026.11.0 config --no-defaults succeeded with exit 0 in a new network namespace and temporary HOME, using the 482 selected inputs and four cached CSS/TTF files. No secrets.yaml staged. No codegen, compiler, device access or OTA. Temporary workspace removed. Diagnostic level counts: {'INFO': 6, 'WARNING': 2}. Private original output retained, not published.

Credential receipt SHA256 795129881ace0ad99fb9376d5a6af8acd836ab74dd55fd6ad6fa963f23975a0b
Dependency receipt SHA256 bc841cc4f20dfee3a5476ad46ef987e4e2f74cb40b5ed34975aa2575e9a1f1a2
Validation receipt SHA256 393afec05af1b683ac0d661239108f870135f59d505814008d5026253651ef7d

Next: audit provisioning route/timeout implementation and cached font provenance; then review generated-code admission separately. No full source sync or hardware qualification.
