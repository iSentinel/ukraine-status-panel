# Public First Flash .476 — offline API synthetic font and actual entrypoint review

The pinned minimal runtime executed read_config(skip_external_update=True) and write_cpp for a synthetic ESP32-S3 / ESP-IDF 5.5.6 profile with a small Noto Sans glyph set. Offline HTTP sentinel and font content checks passed, generated fixture_font present, durable export 118 files / 788174 bytes independently verified. No actual panel generation.

Actual V2 configuration preflight passed with 485 exact inputs and four cached fonts. Expected build path /run/data/build/ukraine-status-panel-public-first-flash, diagnostic SHA256 ebf062dd860d16bf46941121951f287ffb9362599ace7f40ffd9c02bc0e7e49d, deep-copy stripping leaves the original config unchanged; no generated build directory. One intentional provisioning warning remains.

Review bundle contains proposed actual guest source and check-only guard, not an executable generation launcher. Twelve synthetic approval/parser and CLI checks pass, including normal and optimized Python, missing/wrong identities and scope, wrong attempt budget, unsafe permissions and symlink, and unconditional generation denial. No real approval was created. Plan SHA256 fe80036d90783d7de77b5b604ff46c5f5b9fe38a73d0fbf913c9347eb922e310 is review-only, not an approval target.

Next: integrate fixed launcher with prelaunch and postlaunch pin/secret checks, bounded capture, durable export and single-attempt gate. Qualify the exact controller before issuing final approval pins. Transitive actual generation closure and real generated source confidentiality remain unproven. No actual codegen, compilation, OTA or publication.

## Evidence
- offline-api-synthetic-font-20261213-v1: c118b68c0041c0346fe63463e53f5ad176e03e6b338ac8db5686138b4a5dedf1
- actual-entrypoint-preflight-20261213-v1: e1cc5f4e6961aad021571dabfa4caad01724812d600028375b4fd03effb7091b
- actual-codegen-review-bundle-20261213-v1: 536deb399252aebcb7505c55b16bf641eaf535a0668482972a21b3dda52e4661
