"""Fail-closed readiness for the reviewed .463 source, not an OTA image."""

from datetime import datetime
from pathlib import Path

from review433_readiness459 import digest_file, read_json
from review433_readiness461 import BLOCKERS as PARENT_BLOCKERS

ROOT = Path(__file__).resolve().parents[1]
BASE = Path("artifacts/review433-visible-outage463-20261122")
INTENT = BASE / "owner-intent-chat-040343/owner-intent.json"
SOURCE = Path(
    "firmware/ukraine-status-panel-visible-outage-preview-0.115.463-dev.yaml"
)
MAIN = Path("firmware/.esphome/.esphome/build/"
            "usp-visible-outage-preview-0-115-463/src/main.cpp")
PARENT_OTA = Path("artifacts/review433-weather-quality461-20261120/"
                  "frozen-461/firmware.ota.bin")
VERSION = "0.115.463-dev"
FROZEN = BASE / "frozen-463"
PATH_AUDIT = BASE / "repro-audit-chat-061146/path-audit.json"
PATH_AUDIT_SHA = "e88cdb08b0b1fabf9fcc5fcc4515b7dbfe53a473e16a35ac344bdb7328161aad"
MANIFEST = FROZEN / "build-evidence.json"
MANIFEST_SHA = "0cbf868fdef725c853099f2eac7450f9391fb03193d4e906a93d30b861c87bfa"
OTA_SHA = "686aee50f53d6e844ceb673a3c65ddd0f6cdd1a0c5bf275c0ec1de69d2a12387"
COMPILED_MAIN_SHA = (
    "508abd3b9c4ae2d2fcff5c6d436be9f62c5c15c0214a90b697af74a728aa2b9d"
)
FROZEN_FILES = frozenset({
    "firmware.ota.bin", "firmware.elf", "firmware.factory.bin",
    "compile_commands.json", "generated-main.private.cpp",
    "graph-metadata.tar.gz",
})
PINS = {
    BASE / "receipt-final.json":
        "8beaff75a23dad055bc4bdf58a55cb031689ff8de01ef8066288f6a75bfd6030",
    BASE / "source-intent.json":
        "e5d8eded8a8d471fc43695c2a264423363b19432fb442ed2b8ab414d6b127127",
    INTENT:
        "fc5f71bc7f35ba194aa42a4443e9a69a6b7d42b62355c15750f7ba053704658e",
    SOURCE:
        "e828563ffb2e9ada205780f92dc3d55ff20e21895eab3c0e68a09227578158bc",
    MAIN:
        "57d50c852689638c651c1946f7167ac57938395bd7a3e58493563b75e0ce8de4",
    PARENT_OTA:
        "39434137dd66816b9a21253b8fa149e09b92d59e4a9365e26216f0f1b12cab5d",
}
CHECKS = frozenset({
    "463-visible-outage-native", "r43314-outage-confidence460-native",
    "r43315-weather-quality461-native", "r43313-network-qr462-native",
    "463-config", "463-codegen", "463-xtensa",
})


def verify_pins(root, pins):
    """Compare every required artifact against a pinned SHA256."""
    for path, expected in pins.items():
        if digest_file(root, path) != expected:
            raise ValueError(f"Evidence changed: {path}")


def validate(receipt, owner):
    """Refuse mixed version, missing tests and invented acceptance."""
    if receipt.get("candidate") != VERSION:
        raise ValueError("Unexpected source candidate")
    if receipt.get("source_sha256") != PINS[SOURCE]:
        raise ValueError("Unexpected source SHA256")
    if receipt.get("generated_main_sha256") != PINS[MAIN]:
        raise ValueError("Unexpected generated source SHA256")
    if receipt.get("status") != "VISIBLE_OUTAGE463_SOURCE_PASS":
        raise ValueError("Unrecognized source status")
    if set(receipt.get("checks", {})) != CHECKS:
        raise ValueError("Incomplete source QA")
    if any(type(row.get("exit")) is not int or row["exit"] != 0
           for row in receipt["checks"].values()):
        raise ValueError("Source check did not pass")
    if any(type(receipt.get(key)) is not int or receipt[key] != 0
           for key in ("production_builds", "ota_attempts")):
        raise ValueError("Unexpected compile or OTA claim")
    if any(receipt.get(key) is not False for key in
           ("physical_visual_tested", "release_go")):
        raise ValueError("Unexpected acceptance claim")
    if (owner.get("status") != "DECLARATION_RECEIVED_EXACT_IMAGE_UNBOUND"
            or owner.get("source_candidate") != VERSION
            or owner.get("source_sha256") != PINS[SOURCE]
            or owner.get("last_frozen_ota_sha256_reference_only")
            != PINS[PARENT_OTA]):
        raise ValueError("Unrecognized owner intent scope")
    if any(owner.get(key) is not False for key in (
            "owner_confirmed_exact_ota_hash", "formal_owner_record_written",
            "release_approval", "ota_authorized", "release_go")):
        raise ValueError("Owner intent is not exact-image approval")


def validate_build(build):
    """Reject false image approval or generated-source reproducibility."""
    if (build.get("candidate") != VERSION
            or build.get("source_sha256") != PINS[SOURCE]
            or build.get("esphome") != "2026.11.0"
            or build.get("status") !=
            "ISOLATED_COMPILE_PASS_GENERATED_EPOCH_DIFF_RELEASE_NO_GO"):
        raise ValueError("Unexpected frozen build identity")
    if (build.get("prebuild_generated_main_sha256") != PINS[MAIN]
            or build.get("compiled_generated_main_sha256")
            != COMPILED_MAIN_SHA):
        raise ValueError("Unexpected generated epochs")
    if set(build.get("images", {})) != FROZEN_FILES:
        raise ValueError("Incomplete frozen artifacts")
    if (build["images"]["firmware.ota.bin"]["sha256"] != OTA_SHA
            or build["images"]["generated-main.private.cpp"]["sha256"]
            != COMPILED_MAIN_SHA):
        raise ValueError("Unexpected compiled image or main.cpp")
    if any(build.get(key) is not False for key in (
            "generated_main_matches_prebuild",
            "independent_binary_reproducibility", "exact_owner_approval",
            "full_regression", "release_go")):
        raise ValueError("Unproven build acceptance claim")
    if any(type(build.get(key)) is not int or build[key] != 0
           for key in ("device_writes", "ota_attempts")):
        raise ValueError("Unexpected device action")


def collect_build(root):
    """Verify the sealed compiled epoch independently of live build files."""
    build, checksum = read_json(root, MANIFEST)
    if checksum != MANIFEST_SHA:
        raise ValueError("Unexpected frozen manifest")
    validate_build(build)
    verify_pins(root, {
        FROZEN / name: row["sha256"]
        for name, row in build["images"].items()
    })
    verify_pins(root, {
        BASE / name: pin for name, pin in build["evidence_sha256"].items()
    })
    return build


def validate_path_audit(audit):
    """Distinguish explained source paths from binary reproducibility."""
    if (audit.get("status") != "EXACT_HISTORICAL_SHA_RECONSTRUCTED_PATH_ONLY"
            or audit.get("candidate") != VERSION
            or audit.get("compiled_sha256") != COMPILED_MAIN_SHA
            or audit.get("historical_sha256") != PINS[MAIN]
            or audit.get("historical_yaml_path_replacements") != 2053
            or audit.get("non_path_differences") != 0):
        raise ValueError("Invalid generated path comparison")
    if audit.get("historical_bytes_reconstructed") is not True:
        raise ValueError("Historical source digest not reconstructed")
    if any(audit.get(key) is not False for key in (
            "historical_original_file_recovered", "binary_reproducibility",
            "release_go")) or audit.get("ota_attempts") != 0:
        raise ValueError("Unproven codegen acceptance")
    expected = {
        "10001": "ebe81cac343c89549340f632f0d02bcd8f27b000c7bc82c2a41b6faf666fbd99",
        "99991": "b88e4d83a828c4d1e121fbe61002088510a425f7d931a4ac2ffc014488dddb39",
    }
    if audit.get("seed_sha256") != expected:
        raise ValueError("Unexpected independent seed outputs")


def collect_path_audit(root):
    """Check the sealed path result and immutable raw seed outputs."""
    audit, checksum = read_json(root, PATH_AUDIT)
    if checksum != PATH_AUDIT_SHA:
        raise ValueError("Generated path audit changed")
    validate_path_audit(audit)
    verify_pins(root, {
        PATH_AUDIT.parent / f"main-{seed}.private.cpp": pin
        for seed, pin in audit["seed_sha256"].items()
    })
    return audit


def collect_463(root=ROOT):
    """Return source readiness while explicitly withholding release."""
    # The prebuild main.cpp was replaced by normal code generation.
    # Keep the historical SHA in its receipt and verify the new frozen epoch.
    compiled = (root / MANIFEST).exists()
    verify_pins(root, {path: pin for path, pin in PINS.items()
                      if not compiled or path != MAIN})
    receipt, _ = read_json(root, BASE / "receipt-final.json")
    inputs, _ = read_json(root, BASE / "source-intent.json")
    owner, _ = read_json(root, INTENT)
    validate(receipt, owner)
    verify_pins(root, {Path(name): pin for name, pin in inputs.items()})
    verify_pins(root, {
        BASE / (name + ".private.log"): row["log_sha256"]
        for name, row in receipt["checks"].items()
    })
    blockers = [reason for reason in PARENT_BLOCKERS
                if reason != "FULL_461_REGRESSION"]
    blockers += ["FULL_463_BUILD", "FULL_463_REGRESSION"]
    result = {
        "stage": "R433-17", "candidate": VERSION,
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "SOURCE_PASS_RELEASE_NO_GO",
        "software": {
            "source": {"passed": len(CHECKS), "total": len(CHECKS)},
            "source_sha256": PINS[SOURCE],
            "generated_main_sha256": PINS[MAIN],
            "compilation": "NOT_RUN_IN_PINNED_SOURCE_RECEIPT",
            "candidate_ota_sha256": None,
            "parent_461_ota_sha256_reference_only": PINS[PARENT_OTA],
        },
        "owner_intent": "RECEIVED_EXACT_IMAGE_UNBOUND",
        "blockers": blockers, "release_go": False,
        "ota_attempts": 0, "device_modified": False,
        "physical_acceptance": False,
    }
    if compiled:
        build = collect_build(root)
        blockers.remove("FULL_463_BUILD")
        blockers.append("GENERATED_MAIN_EPOCH_MISMATCH")
        result["status"] = "ISOLATED_COMPILE_PASS_EPOCH_DIFF_RELEASE_NO_GO"
        result["software"].update(
            compilation="PASS_ISOLATED",
            candidate_ota_sha256=OTA_SHA,
            compiled_main_sha256=COMPILED_MAIN_SHA,
            prebuild_generated_main_verified_now=False,
            generated_main_matches_prebuild=False,
            independent_binary_reproducibility=False,
            manifest_sha256=MANIFEST_SHA,
            compiled_commands_count=build["compiled_commands_count"],
        )
        if (root / PATH_AUDIT).exists():
            audit = collect_path_audit(root)
            blockers.remove("GENERATED_MAIN_EPOCH_MISMATCH")
            result["status"] = "COMPILE_PASS_PATH_DIFF_EXPLAINED_RELEASE_NO_GO"
            result["software"].update(
                generated_main_path_difference_explained=True,
                historical_sha_reconstructed=True,
                historical_original_file_recovered=False,
                normalized_main_sha256=audit["canonical_sha256"],
                path_audit_sha256=PATH_AUDIT_SHA,
                independent_binary_reproducibility=False,
            )
    return result
