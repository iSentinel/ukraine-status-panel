#!/usr/bin/env python3
"""Audit .422 analogs of old .415 release proofs without sealing a release."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
OLD = "artifacts/release-reconciliation-20261105-r1/"
NEW = "artifacts/0.115.422-dev-physical-20261108-1240/"
PREVIEW = "nov12-release-proof-inventory-1618/"
LIVE = "nov12-proof-review-1725/"
BUILD = "build-fingerprint-and-image-copies-20261108.json"
UART = "uart-owner-approved-20261111-2326/"
ENTRIES = (
    ("frozen/firmware.ota.bin", "firmware.ota.bin", "CHECKED_ANALOG"),
    ("frozen/firmware.factory.bin", "firmware.factory.bin", "CHECKED_ANALOG"),
    ("frozen/firmware.elf", "firmware.elf", "CHECKED_ANALOG"),
    ("frozen/sdkconfig", None, "MISSING_422"),
    ("build-before.txt", BUILD, "PARTIAL_422"),
    ("build-after.txt", BUILD, "PARTIAL_422"),
    ("hardware/machine-final/fingerprint.txt", None, "MISSING_422"),
    ("regression-r4/exit.code", PREVIEW + "full-host465.exit", "CHECKED_ANALOG"),
    ("regression-r4/regression.log", PREVIEW + "full-host465.log", "CHECKED_ANALOG"),
    ("regression-r4/pass-markers.txt", None, "MISSING_422"),
    ("regression-r4/fail-markers.txt", None, "MISSING_422"),
    ("browser-r1/pass-markers.txt", None, "MISSING_422"),
    ("production-compile.exit", BUILD, "PARTIAL_422"),
    ("freeze.exit", None, "MISSING_422"),
    ("ota/ota1.exit", "ota-physical-one-attempt-owner-20261108-1322.json",
     "PARTIAL_422"),
    ("hardware/machine-r3-readonly/exit.code", None, "MISSING_422"),
    ("hardware/machine-r3-readonly/status.json",
     PREVIEW + "post465-power-rollback-final-report.json", "PARTIAL_422"),
    ("hardware/machine-r3-readonly/identity.json",
     LIVE + "identity-now.json", "CHECKED_ANALOG"),
    ("hardware/machine-r3-readonly/production.json", BUILD, "PARTIAL_422"),
    ("hardware/machine-r3-readonly/shelly.json",
     LIVE + "shelly-now.json", "CHECKED_ANALOG"),
    ("hardware/uart-r1/final-summary.json",
     UART + "owner-approved-uart-acceptance-report.json", "PARTIAL_422"),
    ("hardware/uart-r1/uart-main.log",
     UART + "uart-460800-90s.raw", "PARTIAL_422"),
    ("hardware/uart-r1/uart-extension.log", None, "MISSING_422"),
    ("hardware/human-map-temperature-review.md", None, "MISSING_422"),
)


def verified_file(path):
    """Reject a redirected artifact and digest one regular file in chunks."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or redirected evidence: {path.name}")
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def unique_json_pairs(pairs):
    """Reject duplicate fields in saved release evidence."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON evidence field: {key}")
        result[key] = value
    return result


def reject_nonfinite(value):
    """Reject non-standard JSON numeric values."""
    raise ValueError(f"Nonfinite JSON evidence value: {value}")


def json_file(path):
    """Read an expected non-linked small JSON evidence record."""
    verified_file(path)
    if path.stat().st_size > 65536:
        raise ValueError(f"Unexpectedly large JSON: {path.name}")
    data = json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=unique_json_pairs,
        parse_constant=reject_nonfinite)
    if type(data) is not dict:
        raise ValueError(f"Evidence must be object: {path.name}")
    return data


def validate_legacy(draft):
    """Use .415 proof labels for gap coverage, never their approval."""
    keys = list(draft.get("proof_sha256", {}))
    if (draft.get("release_version") != "0.115.415-dev"
            or len(keys) != 24 or len(set(keys)) != 24
            or keys != [name for name, _, _ in ENTRIES]):
        raise ValueError("Historical 24-proof reference changed")
    return keys


def make_matrix(legacy, present):
    """Classify analog presence without pretending proof equivalence."""
    if legacy != [name for name, _, _ in ENTRIES]:
        raise ValueError("Legacy 24-proof specification mismatch")
    items = []
    for name, path, intended in ENTRIES:
        found = path in present if path is not None else False
        status = intended if found else "MISSING_422"
        items.append({"legacy_415_label": name, "422_analog_path": path,
                      "422_analog_status": status,
                      "422_analog_sha256": present.get(path),
                      "accepted_as_formal_422_proof": False})
    return items


def signed_image_gate(base):
    """Verify private Ed25519 manifest against the actual 422 OTA bytes."""
    manifest = base / "ota-compatibility.json"
    image = base / "firmware.ota.bin"
    args = [sys.executable, "-B",
            str(ROOT / "scripts/validate-private-ota-manifest.py"),
            str(manifest), str(image),
            str(base / "ota-compatibility.sig.json"),
            str(ROOT / "security/ota-release-trust.json"),
            "--current-version", "0.115.422-dev"]
    result = subprocess.run(args, capture_output=True, text=True,
                            timeout=50, check=False)
    if result.returncode or "PRIVATE_OTA_SIGNATURE=PASS" not in result.stdout:
        raise ValueError("Private 422 signed OTA validation failed")
    record = json_file(manifest)
    if (record.get("version") != "0.115.422-dev"
            or record["distribution"].get("public") is not False
            or record["image"]["sha256"] != verified_file(image)):
        raise ValueError("Signed image or manifest changed")
    return record["image"]["sha256"]


def build_gate(base):
    """Match all copied binaries to the source-locked build evidence."""
    record = json_file(base / BUILD)
    if (record.get("version_planned") != "0.115.422-dev"
            or record.get("fingerprint_matches") is not True
            or record["source_fingerprint_before"]
            != record["source_fingerprint_after"]):
        raise ValueError("422 build fingerprint is not stable")
    for name, expected in record["copied_private_artifacts"].items():
        path = base / name
        if verified_file(path) != expected["sha256"]:
            raise ValueError(f"422 build artifact differs: {name}")
        if path.stat().st_size != expected["size"]:
            raise ValueError(f"422 artifact size differs: {name}")
    return record["source_fingerprint_before"]


def regression_gate(base):
    """Check actual offline 465-test evidence before classifying analogs."""
    folder = base / PREVIEW
    code = (folder / "full-host465.exit").read_text().strip()
    log = (folder / "full-host465.log").read_text(encoding="utf-8")
    before = verified_file(folder / "source.before-host465.sha256")
    after = verified_file(folder / "source.after-host465.sha256")
    if (code != "0" or log.count("==>") != 465
            or log.count("[SKIP:") != 16
            or "Regression suite: PASS" not in log
            or before != after):
        raise ValueError("Saved 422 host regression or source pin failed")
    return {"positions": 465, "passed": 449,
            "planned_skips": 16, "source_sha_match": True}


def uart_gate(base):
    """Acknowledge the reset risk and only validate saved UART bytes."""
    folder = base / UART
    summary = json_file(folder / "owner-approved-uart-acceptance-report.json")
    digest = verified_file(folder / "uart-460800-90s.raw")
    if (summary["firmware_version"] != "0.115.422-dev"
            or summary["raw_sha256"] != digest
            or summary["probable_reset_on_uart_open"] is not True
            or summary["uart_timing_profiles"] != 13):
        raise ValueError("Saved UART report or reset-risk flags differ")
    return {"profiles": 13, "probable_reset_on_open": True}


def additional_gates(base):
    """Keep owner, physical version and accepted rollback distinct."""
    power = json_file(base / LIVE / "shelly-now.json")
    identity = json_file(base / LIVE / "identity-now.json")
    if (power["status"] != "GO_NORMAL_VOLTAGE_OBSERVED"
            or identity["version"] != "0.115.422-dev"):
        raise ValueError("Current physical identity or voltage not verified")
    frozen = ROOT / "artifacts/0.115.414-esphome102-no-jaam"
    reference = json_file(frozen / "frozen-manifest.json")
    if reference.get("version") != "0.115.414-dev":
        raise ValueError("Accepted rollback version changed")
    for name, digest in reference["checksums"].items():
        if verified_file(frozen / "frozen" / name) != digest:
            raise ValueError("Accepted rollback contents changed")
    if len(reference["checksums"]) != 4:
        raise ValueError("Frozen rollback proof count changed")
    approval = json_file(ROOT / ".work-state/receipt-v2-owner-approval.json")
    policy = json_file(ROOT / ".work-state/release-approval-policy.json")
    if (policy["supported_release"] != "0.115.415-dev"
            or approval["release_version"] != "0.115.415-dev"):
        raise ValueError("Historical policy or approval was replaced")
    return power["voltages"]


def inspect():
    """Construct a version-isolated, hash-pinned gap report only."""
    base = ROOT / NEW
    old = json_file(ROOT / OLD / "reconciliation-receipt-draft.json")
    labels = validate_legacy(old)
    ota_sha = signed_image_gate(base)
    build_sha = build_gate(base)
    voltage = additional_gates(base)
    regression = regression_gate(base)
    uart = uart_gate(base)
    present = {}
    for _, relative, _ in ENTRIES:
        if relative:
            present[relative] = verified_file(base / relative)
    rows = make_matrix(labels, present)
    totals = {kind: sum(row["422_analog_status"] == kind for row in rows)
              for kind in ("CHECKED_ANALOG", "PARTIAL_422", "MISSING_422")}
    return {
        "status": "422_ANALOG_GAP_MATRIX_REVIEW_ONLY_RELEASE_NO_GO",
        "target_version": "0.115.422-dev",
        "legacy_reference_version": old["release_version"],
        "legacy_415_receipt_sha256":
            verified_file(ROOT / OLD / "reconciliation-receipt-draft.json"),
        "signed_private_ota_sha256": ota_sha,
        "422_build_source_fingerprint": build_sha,
        "current_voltages_v": voltage, "saved_regression_verified": regression,
        "saved_uart_verified": uart,
        "legacy_24_proof_labels": len(rows),
        "422_analog_summary": totals,
        "422_version_sealed_proofs_verified": 0,
        "legacy_proofs_transferable": False,
        "browser_tests_skipped_in_host465": True,
        "UART_open_may_reset_device": True,
        "owner_release_422_exists": False,
        "accepted_rollback": "0.115.414-dev",
        "next_action": "New 422-specific 24-proof mapping, review and approval",
        "may_accept_release": False, "may_flash_ota": False,
        "device_contacted": False, "device_writes": 0,
        "proof_rows": rows,
    }


def main():
    """Write an exclusive advisory record, with no physical device action."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = inspect()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    logger.info("422_RELEASE_ANALOG_MATRIX={} totals={}",
                result["status"], result["422_analog_summary"])


if __name__ == "__main__":
    main()
