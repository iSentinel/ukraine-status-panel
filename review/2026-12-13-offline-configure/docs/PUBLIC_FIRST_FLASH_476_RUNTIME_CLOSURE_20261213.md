# Public First Flash .476 — runtime closure and isolated import V1

All 83 installed distributions matched their previously pinned RECORD metadata. 9,795 hashed entries matched both SHA256 and size; 83 self-RECORD entries retained; 136,568,098 bytes. No missing entries, symlinks, duplicate ownership or other untracked site-package files were observed; 939 untracked pycache files excluded. Installed RECORD consistency is not independent wheel provenance.

Standard library inventory includes 653 non-cache regular files and two symlinks. Static readelf traversal starts from 173 ELF objects and resolves 196 unique objects, with 23 system libraries including the loader, zero missing or ambiguous candidates in the observed heuristic. It is not an actual dynamic loader trace; dlopen, NSS, inherited RPATH and hardware-dependent resolution remain open.

A fresh temporary root copied every pinned package/stdlib file and system library, recreated the selected relative sysconfig and SONAME aliases, and excluded sitecustomize and untracked bytecode. The interpreter hash matched the earlier receipt. The root was mounted read-only with nosuid/nodev in a private mount namespace and network namespace. Both import-only runs passed as UID/GID 65534 with no-new-privileges, no inherited FDs 3–255, no project root, proc/sys, shell, git or compiler in the guest, and 83 distributions visible. Imports cover esphome.config, codegen, espidf build_gen, font, YAML, PIL.Image, cryptography, ssl and ctypes. Temporary staging removed. No actual profile, codegen, SDK, target build or device action.

The next independent gate is a pinned reusable staging implementation with synthetic missing-dependency and write-denial fixtures, a bounded writable-output mount and synthetic generation/export. No existing .478 approval is transferred; actual .476 generation remains blocked pending new qualified launcher and exact approval.

## Evidence
- runtime-payload-20261213-v1/receipt.json: e9c72e8b61f6a56d58f234b2d44749bbe93462b9aa92349be1ad30df9c5a61e4
- stdlib-elf-inventory-20261213-v1/receipt.json: f5dc215e695c04aaff95a40ccf71b0378d48c3d085516cdb5f264c3b33fe652e
- minimal-runtime-import-20261213-v1/receipt.json: 76ee2cce4bff1c76ca7f763ce30bba8a23438ac0b5af1cd6a8d56d928ad2435f
