#!/usr/bin/env python3
"""Audit real QR423 evidence without accepting or modifying a firmware release."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
REL = "artifacts/0.115.423-dev-qr-preview-20261113-0312/"
QA = ("artifacts/0.115.422-dev-physical-20261108-1240/"
      "nov13-qr-webui-development/")
LEGACY = "artifacts/release-reconciliation-20261105-r1/reconciliation-receipt-draft.json"
LABELS = (
    ("frozen/firmware.ota.bin", REL + "firmware.ota.bin", "FOUND"),
    ("frozen/firmware.factory.bin", REL + "firmware.factory.bin", "FOUND"),
    ("frozen/firmware.elf", REL + "firmware.elf", "FOUND"),
    ("frozen/sdkconfig", None, "MISSING"),
    ("build-before.txt", REL + "QA-UNSIGNED-MANIFEST.json", "PARTIAL"),
    ("build-after.txt", REL + "QA-UNSIGNED-MANIFEST.json", "PARTIAL"),
    ("hardware/machine-final/fingerprint.txt", None, "MISSING"),
    ("regression-r4/exit.code", QA + "full-host469-qr-final.exit", "FOUND"),
    ("regression-r4/regression.log", QA + "full-host469-qr-final.log", "FOUND"),
    ("regression-r4/pass-markers.txt", None, "MISSING"),
    ("regression-r4/fail-markers.txt", None, "MISSING"),
    ("browser-r1/pass-markers.txt", None, "MISSING"),
    ("production-compile.exit", REL + "QA-UNSIGNED-MANIFEST.json", "PARTIAL"),
    ("freeze.exit", None, "MISSING"),
    ("ota/ota1.exit", REL + "owner-single-ota-transport.exit", "FOUND"),
    ("hardware/machine-r3-readonly/exit.code",
     REL + "qr423-postota-passive-70s.exit", "PARTIAL"),
    ("hardware/machine-r3-readonly/status.json",
     REL + "owner-single-ota-final-readonly-health.json", "PARTIAL"),
    ("hardware/machine-r3-readonly/identity.json",
     REL + "post-owner-followup-identity.json", "FOUND"),
    ("hardware/machine-r3-readonly/production.json",
     REL + "QA-UNSIGNED-MANIFEST.json", "PARTIAL"),
    ("hardware/machine-r3-readonly/shelly.json",
     REL + "post-owner-followup-shelly-5x1.json", "FOUND"),
    ("hardware/uart-r1/final-summary.json", None, "MISSING"),
    ("hardware/uart-r1/uart-main.log", None, "MISSING"),
    ("hardware/uart-r1/uart-extension.log", None, "MISSING"),
    ("hardware/human-map-temperature-review.md",
     REL + "owner-qr423-visual-feedback-20261113.json", "PARTIAL"),
)


def unique_pairs(pairs):
    """Reject ambiguous duplicate JSON fields in release proof records."""
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate evidence key: {name}")
        result[name] = value
    return result


def reject_nonfinite(value):
    """Disallow non-JSON numeric values in signed-evidence metadata."""
    raise ValueError(f"Nonfinite evidence value: {value}")


def verified_file(path):
    """Digest a real regular file, not a symlink or a missing evidence path."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or redirected proof: {path.name}")
    digest = sha256()
    with path.open("rb") as stream:
        for piece in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(piece)
    return digest.hexdigest()


def read_json(path):
    """Read small strict JSON records with proof-level input validation."""
    verified_file(path)
    if path.stat().st_size > 131072:
        raise ValueError(f"Oversized proof metadata: {path.name}")
    result = json.loads(path.read_text(encoding="utf-8"),
                        object_pairs_hook=unique_pairs,
                        parse_constant=reject_nonfinite)
    if type(result) is not dict:
        raise ValueError("Expected a JSON proof object")
    return result


def verify_source_qa(base):
    """Verify original QR423 build inputs and full 469-case QA evidence."""
    build = read_json(base / "QA-UNSIGNED-MANIFEST.json")
    if build["preview_firmware_version"] != "0.115.423-dev":
        raise ValueError("QA build reports the wrong firmware version")
    if (build.get("compile_exit_code") != 0
            or build.get("artifact_signed_for_release") is not False):
        raise ValueError("QR423 saved build QA status changed")
    for name, entry in build["artifacts"].items():
        file_path = base / name
        if (verified_file(file_path) != entry["sha256"]
                or file_path.stat().st_size != entry["bytes"]):
            raise ValueError(f"Build artifact mismatch: {name}")
    for name, key in (("firmware/ukraine-status-panel.yaml", "source_yaml_sha256"),
                      ("firmware/ukraine-status-panel-qr-preview-0.115.423-dev.yaml",
                       "build_profile_sha256"),
                      ("include/usp_webui_qr_url.h", "qr_url_helper_sha256")):
        if verified_file(ROOT / name) != build[key]:
            raise ValueError(f"Compiled QR source modified: {name}")
    if verified_file(ROOT / QA / "qr-preview-423-compile.log") != build["compile_log_sha256"]:
        raise ValueError("Compiled QA log differs from build manifest")
    return build


def verify_regression():
    """Require full host469 PASS and exact original source hash continuity."""
    root = ROOT / QA
    if (root / "full-host469-qr-final.exit").read_text().strip() != "0":
        raise ValueError("Original host469 regression failed")
    log = (root / "full-host469-qr-final.log").read_text(encoding="utf-8")
    before = root / "qr-source-before-host469-final-sha256.txt"
    after = root / "qr-source-after-host469-final-sha256.txt"
    if (log.count("==>") != 469 or log.count("[SKIP:") != 16
            or "Regression suite: PASS" not in log
            or before.read_bytes() != after.read_bytes()):
        raise ValueError("Host469 QA or source pin mismatch")
    return {"total": 469, "pass": 453, "planned_skip": 16,
            "log_sha256": verified_file(root / "full-host469-qr-final.log")}


def verify_signed_image(base):
    """Reverify Ed25519 signed manifest and exact authorized OTA bytes."""
    args = [sys.executable, str(ROOT / "scripts/validate-private-ota-manifest.py"),
            str(base / "ota-compatibility.json"), str(base / "firmware.ota.bin"),
            str(base / "ota-compatibility.sig.json"),
            str(ROOT / "security/ota-release-trust.json"),
            "--current-version", "0.115.422-dev"]
    result = subprocess.run(args, capture_output=True, text=True,
                            timeout=45, check=False)
    if result.returncode or "PRIVATE_OTA_SIGNATURE=PASS" not in result.stdout:
        raise ValueError("Private QR423 OTA signature verification failed")
    record = read_json(base / "ota-compatibility.json")
    digest = verified_file(base / "firmware.ota.bin")
    if (record["version"] != "0.115.423-dev"
            or record["distribution"]["public"] is not False
            or record["image"]["sha256"] != digest
            or digest != "00791ca440882033a29001d7687f7b9a016d53477f7b5c77d4265819b578b14b"):
        raise ValueError("QR423 signed manifest/image mismatch")
    return digest


def check_owner_claims(feedback, health, identity, consent):
    """Accept only actual owner's QR functionality report, not a release."""
    expected = "00791ca440882033a29001d7687f7b9a016d53477f7b5c77d4265819b578b14b"
    if (feedback["owner_direct_statement"] != "Все работает"
            or feedback["qr_function_owner_acceptance"] != "PASS"
            or feedback["formal_software_release_seal"] != "NOT_REQUESTED_NOT_PERFORMED"
            or feedback["wifi_ip_change_and_offline_behavior_physically_checked"] is not False
            or feedback["original_signed_ota_sha256"] != expected
            or health["postboot_device_version"] != "0.115.423-dev"
            or health["image_sha256"] != expected
            or health["ota_attempts"] != 1 or health["automatic_retries"] != 0
            or health["accepted_release_promoted"] is not False
            or identity["version"] != "0.115.423-dev"
            or consent["image_sha256"] != expected
            or consent["authorized_attempts"] != 1
            or consent["retry_authorized"] is not False):
        raise ValueError("Physical owner evidence or release boundary invalid")


def check_policy_pair(policy, approval):
    """Keep one-time OTA consent separate from the older .415 release seal."""
    if (policy["supported_release"] != "0.115.415-dev"
            or approval["release_version"] != "0.115.415-dev"
            or policy["proof_files_required"] != 24
            or policy["manual_owner_approval_required"] is not True):
        raise ValueError("Historical owner approval/policy changed")


def verify_owner(base):
    """Separate one-time OTA consent from QR function and release approval."""
    feedback = read_json(base / "owner-qr423-visual-feedback-20261113.json")
    health = read_json(base / "owner-single-ota-final-readonly-health.json")
    identity = read_json(base / "post-owner-followup-identity.json")
    consent = read_json(base / "owner-approval-one-ota-20261113-0711-intent.json")
    check_owner_claims(feedback, health, identity, consent)
    return {"owner_verbatim": feedback["owner_direct_statement"],
            "installed_version": identity["version"], "one_ota": True,
            "ip_change_tested": False, "release_approved": False}


def verify_policy():
    """Block implicit release approval through the historical 415 policy."""
    policy = read_json(ROOT / ".work-state/release-approval-policy.json")
    approval = read_json(ROOT / ".work-state/receipt-v2-owner-approval.json")
    check_policy_pair(policy, approval)
    frozen = ROOT / "artifacts/0.115.414-esphome102-no-jaam"
    manifest = read_json(frozen / "frozen-manifest.json")
    if manifest["version"] != "0.115.414-dev" or len(manifest["checksums"]) != 4:
        raise ValueError("Accepted rollback manifest changed")
    for name, expected in manifest["checksums"].items():
        if verified_file(frozen / "frozen" / name) != expected:
            raise ValueError("Frozen accepted rollback was modified")
    return "0.115.414-dev"


def make_matrix(labels, present):
    """Compare historical 24 categories, never transferring release proofs."""
    expected = [name for name, _, _ in LABELS]
    if labels != expected:
        raise ValueError("Historical 24-proof labels changed")
    rows = []
    for old, path, status in LABELS:
        exists = path in present if path else False
        rows.append({"historical_415_label": old,
                     "423_analog_path": path if exists else None,
                     "status": status if exists else "MISSING",
                     "sha256": present.get(path),
                     "accepted_as_423_release_proof": False})
    return rows


def audit():
    """Recheck exact saved evidence; produce unsigned no-go advisory only."""
    base = ROOT / REL
    draft = read_json(ROOT / LEGACY)
    if draft.get("release_version") != "0.115.415-dev":
        raise ValueError("Unexpected historical receipt version")
    signed = verify_signed_image(base)
    build = verify_source_qa(base)
    regression = verify_regression()
    owner = verify_owner(base)
    rollback = verify_policy()
    present = {relative: verified_file(ROOT / relative)
               for _, relative, _ in LABELS if relative is not None}
    rows = make_matrix(list(draft["proof_sha256"]), present)
    counts = {key: sum(row["status"] == key for row in rows)
              for key in ("FOUND", "PARTIAL", "MISSING")}
    return {"status": "423_EVIDENCE_FOUND_FORMAL_RELEASE_NO_GO",
            "candidate": "0.115.423-dev",
            "signed_ota_sha256": signed,
            "build_artifacts": list(build["artifacts"]),
            "host_qa": regression, "owner_evidence": owner,
            "accepted_rollback": rollback,
            "historical_24_category_summary": counts,
            "historical_reference_version": draft["release_version"],
            "legacy_proofs_transferable": False,
            "423_version_sealed_proof_rows": 0,
            "approval_for_ota_is_approval_for_release": False,
            "formal_owner_release_approval": False,
            "firmware_release_promotable": False,
            "unsigned_advisory_only": True,
            "device_contacted": False, "device_writes": 0,
            "uart_openings": 0, "new_ota_attempts": 0,
            "proof_rows": rows}


def main():
    """Persist one exclusive private advisory, not a signed release receipt."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = audit()
    fd = os.open(args.output, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    logger.info("QR423_RELEASE_EVIDENCE={} summary={}",
                result["status"], result["historical_24_category_summary"])


if __name__ == "__main__":
    main()
