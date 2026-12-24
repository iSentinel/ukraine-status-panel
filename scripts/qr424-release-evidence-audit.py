#!/usr/bin/env python3
"""Audit 24 version-specific QR424 release proofs without accepting release."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = Path("artifacts/0.115.424-dev-map-guard-owner-ota-20261113")
EVIDENCE = BASE / "nov14-owner-release-evidence"
AFTER = BASE / "nov13-postota-2014"
OWNER = BASE / "owner-map-jitter-visual-feedback-20261114.json"
UART = BASE / "nov14-owner-uart75-reset-risk-approved"
APPROVAL = EVIDENCE / "owner-approval-direct-chat-20261114.json"
VERSION = "0.115.424-dev"
EXPECTED_IMAGE = "dc855edc6fc108ee4b21631145de795eb7a09653bf7d782bab94c881fa802690"
VERIFIED = "VERIFIED_VERSION_BOUND"
PARTIAL = "PARTIAL_NOT_SEALED"
MISSING = "MISSING_NOT_PERFORMED"

# These are the historical categories, not proof that .415 can approve .424.
PROOFS = (
    (1, "OTA exact signed image", VERIFIED, EVIDENCE / "frozen/firmware.ota.bin"),
    (2, "Factory exact image", VERIFIED, EVIDENCE / "frozen/firmware.factory.bin"),
    (3, "ELF exact image", VERIFIED, EVIDENCE / "frozen/firmware.elf"),
    (4, "SDK config independent reproducibility", PARTIAL, EVIDENCE / "frozen/sdkconfig"),
    (5, "Complete prebuild environment", PARTIAL, BASE / "build-outer-before.sha256"),
    (6, "Complete postbuild environment", PARTIAL, BASE / "build-outer-after.sha256"),
    (7, "Flash-level hardware/source provenance", PARTIAL, EVIDENCE / "approval-day-native-424-identity.json"),
    (8, "Independent final .424 regression job", PARTIAL, AFTER / "full-host481.exit"),
    (9, "Independent final .424 regression log", PARTIAL, AFTER / "full-host481.log"),
    (10, "Machine-derived host regression pass markers", VERIFIED, EVIDENCE / "regression-pass-markers.txt"),
    (11, "Empty host regression failure markers", VERIFIED, EVIDENCE / "regression-fail-markers.txt"),
    (12, "Real browser form acceptance", PARTIAL, BASE / "postboot-webui-unauth-headers.txt"),
    (13, "Version-bound production compile receipt", VERIFIED, BASE / "build.exit"),
    (14, "Formal immutable release freeze/transaction", PARTIAL, EVIDENCE / "evidence-snapshot-manifest.json"),
    (15, "Exact authorized .424 encrypted OTA transport", VERIFIED, BASE / "ota-transport.exit"),
    (16, "Physical postboot sampling exit result", VERIFIED, BASE / "postboot-rgb-60s.exit"),
    (17, "Physical read-only health and power report", VERIFIED, BASE / "postboot-identity-web-security-result.json"),
    (18, "Installed .424 Native API identity", VERIFIED, EVIDENCE / "approval-day-native-424-identity.json"),
    (19, "Independent flash/source correlation", PARTIAL, BASE / "build-verified-manifest.json"),
    (20, "Power measurement near physical check", VERIFIED, EVIDENCE / "approval-day-shelly-5x2.json"),
    (21, "Contemporary UART final summary", VERIFIED, UART / "uart-75s-summary.json"),
    (22, "Contemporary UART raw trace", VERIFIED, UART / "uart-75s.raw"),
    (23, "Contemporary UART extension trace", MISSING, None),
    (24, "Full owner Map/Weather/QR visual matrix", PARTIAL, OWNER),
)


def read_json(path):
    """Load an exact local artifact, never accept a symlink."""
    absolute = ROOT / path
    if not absolute.is_file() or absolute.is_symlink():
        raise ValueError(f"Unsafe or missing evidence: {path}")
    return json.loads(absolute.read_text(encoding="utf-8"))


def hash_file(path):
    """Hash existing concrete evidence without copying its private content."""
    absolute = ROOT / path
    if not absolute.is_file() or absolute.is_symlink():
        raise ValueError(f"Unsafe or missing evidence: {path}")
    digest = sha256(absolute.read_bytes()).hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": absolute.stat().st_size}


def verify_signature():
    """Verify exact OTA image using the source-controlled trust anchor."""
    cmd = [
        sys.executable, "-B",
        str(ROOT / "scripts/validate-private-ota-manifest.py"),
        str(ROOT / BASE / "ota-compatibility.json"),
        str(ROOT / BASE / "firmware.ota.bin"),
        str(ROOT / BASE / "ota-compatibility.sig.json"),
        str(ROOT / "security/ota-release-trust.json"),
        "--current-version", VERSION,
    ]
    result = subprocess.run(
        cmd, cwd=ROOT, check=False, capture_output=True,
        text=True, timeout=45)
    if result.returncode or "PRIVATE_OTA_SIGNATURE=PASS" not in result.stdout:
        raise ValueError("QR424 exact image Ed25519 verifier refused")
    return hash_file(BASE / "firmware.ota.bin")


def verify_baseline():
    """Require unaltered snapshot, build hash and owner statement."""
    image = verify_signature()
    if image["sha256"] != EXPECTED_IMAGE:
        raise ValueError("Current private image SHA differs from approved candidate")
    snapshot = read_json(EVIDENCE / "evidence-snapshot-manifest.json")
    assert snapshot["target"] == VERSION
    assert snapshot["status"] == "PASS_EXACT_BUILD_SNAPSHOT_NOT_FORMAL_RELEASE"
    for filename, info in snapshot["four_frozen_files"].items():
        actual = hash_file(EVIDENCE / "frozen" / filename)
        assert actual["sha256"] == info["sha256"]
        assert actual["bytes"] == info["bytes"]
    assert (ROOT / AFTER / "full-host481.exit").read_text().strip() == "0"
    assert (ROOT / AFTER / "full-host481-before.sha256").read_bytes() == (
        ROOT / AFTER / "full-host481-after.sha256").read_bytes()
    assert (ROOT / BASE / "build-outer-before.sha256").read_bytes() == (
        ROOT / BASE / "build-outer-after.sha256").read_bytes()
    return image


def verify_owner():
    """Validate explicit consent but refuse unconfirmed SHA transaction."""
    approval = read_json(APPROVAL)
    optical = read_json(OWNER)
    if (approval["target_version"] != VERSION
            or approval["owner_release_consent_received"] is not True
            or approval["release_applied"] is not False
            or approval["owner_explicit_apply_transaction_confirmation"] is not False):
        raise ValueError("Owner consent is not scoped safely to .424")
    if (optical["device_version_context"] != VERSION
            or optical["full_owner_retest_matrix"] != "INCOMPLETE"):
        raise ValueError("Reported optical feedback was overstated")
    return hash_file(APPROVAL)



def verify_build_details():
    """Require exact archived build SHA and successful compile receipt."""
    info = read_json(BASE / "build-verified-manifest.json")
    assert info["target_version"] == VERSION
    assert info["source_before_after"] == "MATCH"
    assert (ROOT / BASE / "build.exit").read_text().strip() == "0"
    log = (ROOT / BASE / "build.private.log").read_text(errors="replace")
    assert "INFO Successfully compiled program." in log
    for name in ("firmware.ota.bin", "firmware.factory.bin", "firmware.elf"):
        expected = info["artifacts"][name]
        actual = hash_file(BASE / name)
        assert expected["sha256"] == actual["sha256"]
        assert expected["bytes"] == actual["bytes"]
        assert hash_file(EVIDENCE / "frozen" / name)["sha256"] == actual["sha256"]
    return True


def verify_regression_details():
    """Require 465 actual pass markers, 16 skips, zero failures, exit0."""
    assert (ROOT / AFTER / "full-host481.exit").read_text().strip() == "0"
    lines = (ROOT / AFTER / "full-host481.log").read_text().splitlines()
    assert lines[-1] == "Regression suite: PASS"
    markers = [row for row in lines if row.startswith("==> ")]
    assert len(markers) == 481
    passes = [row for row in markers if "[SKIP:" not in row]
    skips = [row for row in markers if "[SKIP:" in row]
    assert len(passes) == 465 and len(skips) == 16
    assert (ROOT / EVIDENCE / "regression-pass-markers.txt").read_text() == (
        "\n".join(passes) + "\n")
    assert (ROOT / EVIDENCE / "regression-planned-skips.txt").read_text() == (
        "\n".join(skips) + "\n")
    assert (ROOT / EVIDENCE / "regression-fail-markers.txt").read_bytes() == b""
    return True


def verify_device_details():
    """Verify historical OTA and read-only data without flash attestation."""
    assert (ROOT / BASE / "ota-transport.exit").read_text().strip() == "0"
    log = (ROOT / BASE / "ota-transport.private.log").read_text()
    assert log.count("INFO Uploading ") == 1
    assert "INFO Encrypted connection established" in log
    assert "INFO OTA successful" in log
    assert (ROOT / BASE / "postboot-rgb-60s.exit").read_text().strip() == "0"
    health = read_json(BASE / "postboot-identity-web-security-result.json")
    assert health["status"] == "PASS_TWO_NATIVE_IDENTITIES_60S_RGB_WEB_DIGEST"
    assert health["firmware_version"] == VERSION
    assert health["webui_unauth_http"] == 401
    assert health["webui_auth"] == "Digest"
    ident = read_json(EVIDENCE / "approval-day-native-424-identity.json")
    assert ident["version"] == VERSION
    assert ident["build"] == "2026-11-13 19:40:04 +0200"
    return True


def verify_power_details():
    """Require contemporaneous Shelly GO and unchanged accepted rollback."""
    power = read_json(EVIDENCE / "approval-day-shelly-5x2.json")
    assert power["status"] == "GO_NORMAL_VOLTAGE_OBSERVED"
    assert len(power["voltages"]) == 5
    root = Path("artifacts/0.115.414-esphome102-no-jaam")
    original = read_json(root / "frozen-manifest.json")
    assert original["version"] == "0.115.414-dev"
    assert len(original["checksums"]) == 4
    for name, digest in original["checksums"].items():
        assert hash_file(root / "frozen" / name)["sha256"] == digest
    return True



def verify_uart_details():
    """Bind 75s raw serial to real .424 before/after identity and reboot."""
    summary = read_json(UART / "uart-75s-summary.json")
    after = read_json(UART / "uart-75s-owner-reset-observed-technical-evidence.json")
    owner = read_json(UART / "owner-uart75-risk-approval.json")
    assert (ROOT / UART / "uart-75s-capture.exit").read_text().strip() == "0"
    assert owner["authorized_serial_open_attempts"] == 1
    assert owner["repeat_serial_open_authorized"] is False
    assert owner["duration_seconds"] == 75
    raw = hash_file(UART / "uart-75s.raw")
    assert raw["bytes"] == summary["bytes"] == after["bytes"] == 16967
    assert raw["sha256"] == summary["raw_sha256"] == after["raw_sha256"]
    assert summary["requested_seconds"] == 75
    assert 75 <= summary["elapsed_seconds"] < 85
    assert summary["serial_write_calls"] == 0
    assert summary["dtr_rts_asserted_by_script"] is False
    assert after["firmware_version"] == VERSION
    assert after["usb_open_temporally_associated_reboot"] is True
    assert after["reboot_inferred_from_uptime_drop"] is True
    assert after["hardware_reset_cause_proven"] is False
    assert after["postboot_continuity_stable_60s"] is True
    assert after["uart_extension_session"] == "NOT_PERFORMED"
    assert after["owner_optical_after_reboot"] == "NOT_TESTED"
    for name in ("pre-uart-native-424-identity.json",
                 "post-uart-native-424-identity.json"):
        observed = read_json(UART / name)
        assert observed["version"] == VERSION
        assert observed["build"] == "2026-11-13 19:40:04 +0200"
    return True


def rows():
    """Report only verified exact files; never fill in unperformed UART."""
    values = []
    for number, label, status, path in PROOFS:
        if (status == VERIFIED and path is None) or (status == MISSING and path is not None):
            raise ValueError("Misclassified or fabricated release evidence")
        proof = {"number": number, "criterion": label, "status": status,
                 "source": hash_file(path) if path else None}
        values.append(proof)
    assert len(values) == 24
    assert [value["number"] for value in values] == list(range(1, 25))
    return values


def report():
    """Describe the strict release barrier with real countable categories."""
    image = verify_baseline()
    verify_build_details()
    verify_regression_details()
    verify_device_details()
    verify_power_details()
    verify_uart_details()
    approval = verify_owner()
    proof_rows = rows()
    counts = {key: sum(row["status"] == key for row in proof_rows)
              for key in (VERIFIED, PARTIAL, MISSING)}
    assert sum(counts.values()) == 24
    assert counts == {VERIFIED: 13, PARTIAL: 10, MISSING: 1}
    return {
        "schema": "usp-qr424-24-release-proof-audit-v1",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "target_version": VERSION,
        "status": "NO_GO_OWNER_CONSENT_RECEIVED_PROOFS_INCOMPLETE",
        "owner_approval_received": True,
        "owner_approval": approval,
        "owner_exact_hash_apply_approval_received": False,
        "private_signed_image": image,
        "category_count": 24,
        "status_counts": counts,
        "full_version_sealed_release_proof_count": counts[VERIFIED],
        "all_release_proofs_verified": False,
        "may_apply_release": False,
        "may_change_accepted_pointer": False,
        "actual_accepted_rollback": "0.115.414-dev",
        "legacy_415_acceptance_route_reused": False,
        "missing_categories": [row["criterion"] for row in proof_rows
                               if row["status"] != VERIFIED],
        "uart_75s_capture_verified": True,
        "usb_open_temporally_associated_reboot": True,
        "uart_extension_capture_performed": False,
        "owner_optical_after_uart_reboot": "NOT_TESTED",
        "rows": proof_rows,
        "ota_attempts_for_this_audit": 0,
        "device_writes": 0,
    }


def main():
    """Print only count summary and optionally write a private JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    summary = report()
    if args.output:
        if args.output.exists() or not args.output.parent.is_dir():
            parser.error("Output must not exist and parent must be real")
        data = (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode()
        descriptor = os.open(
            args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    logger.info("QR424_PROOF_AUDIT={} verified={} partial={} missing={}",
                summary["status"], summary["status_counts"][VERIFIED],
                summary["status_counts"][PARTIAL],
                summary["status_counts"][MISSING])


if __name__ == "__main__":
    main()
