#!/usr/bin/env python3
"""Fail-closed native QA for historical approval isolation of QR423."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def audit_module():
    """Read the version-isolated auditor without invoking its CLI."""
    filename = ROOT / "tests/firmware-423-release-evidence-audit.py"
    spec = importlib.util.spec_from_file_location("qr423audit", filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(call):
    """Require malformed or mismatched evidence to fail safely."""
    try:
        call()
    except (KeyError, ValueError, OSError):
        return 1
    raise AssertionError("Forged QR423 evidence was accepted")


def json_cases(module, folder):
    """Reject duplicate keys, NaN, JSON arrays and symlinks."""
    path = folder / "input.json"
    path.write_text('{"valid":true}')
    assert module.read_json(path)["valid"] is True
    count = 1
    for payload in ('{"version":"415","version":"423"}',
                    '{"voltage":NaN}', '[]'):
        path.write_text(payload)
        count += reject(lambda: module.read_json(path))
    path.write_text('{"valid":true}')
    link = folder / "link.json"
    link.symlink_to(path)
    count += reject(lambda: module.read_json(link))
    return count


def policy_cases(module):
    """Prove an OTA owner statement cannot transfer a .415 release seal."""
    policy = module.read_json(ROOT / ".work-state/release-approval-policy.json")
    approval = module.read_json(ROOT / ".work-state/receipt-v2-owner-approval.json")
    module.check_policy_pair(policy, approval)
    total = 1
    for key, value in (("supported_release", "0.115.423-dev"),
                       ("proof_files_required", 23),
                       ("manual_owner_approval_required", False)):
        bad = deepcopy(policy)
        bad[key] = value
        total += reject(lambda: module.check_policy_pair(bad, approval))
    bad_approval = deepcopy(approval)
    bad_approval["release_version"] = "0.115.423-dev"
    return total + reject(lambda: module.check_policy_pair(policy, bad_approval))


def owner_cases(module):
    """Preserve real owner's words, scope, OTA count, and exact image hash."""
    base = ROOT / module.REL
    names = ("owner-qr423-visual-feedback-20261113.json",
             "owner-single-ota-final-readonly-health.json",
             "post-owner-followup-identity.json",
             "owner-approval-one-ota-20261113-0711-intent.json")
    original = [module.read_json(base / name) for name in names]
    module.check_owner_claims(*original)
    total = 1
    for index, key, value in (
            (0, "owner_direct_statement", "QR not tested"),
            (0, "formal_software_release_seal", "APPROVED"),
            (0, "wifi_ip_change_and_offline_behavior_physically_checked", True),
            (0, "original_signed_ota_sha256", "0" * 64),
            (1, "ota_attempts", 2), (1, "accepted_release_promoted", True),
            (2, "version", "0.115.422-dev"), (3, "authorized_attempts", 2),
            (3, "image_sha256", "f" * 64)):
        mutated = deepcopy(original)
        mutated[index][key] = value
        total += reject(lambda: module.check_owner_claims(*mutated))
    return total


def matrix_cases(module):
    """Keep all 24 category analogs separate from accepted proof rows."""
    labels = [name for name, _, _ in module.LABELS]
    paths = {path: "a" * 64 for _, path, _ in module.LABELS if path}
    rows = module.make_matrix(labels, paths)
    assert len(rows) == 24
    assert all(row["accepted_as_423_release_proof"] is False for row in rows)
    counts = {kind: sum(row["status"] == kind for row in rows)
              for kind in ("FOUND", "PARTIAL", "MISSING")}
    assert counts == {"FOUND": 8, "PARTIAL": 7, "MISSING": 9}
    changed = list(labels)
    changed[0] = "frozen/firmware.fake.bin"
    total = 2 + reject(lambda: module.make_matrix(changed, paths))
    missing = dict(paths)
    missing.pop(module.LABELS[0][1])
    assert module.make_matrix(labels, missing)[0]["status"] == "MISSING"
    return total + 1


def signed_cases(module, folder):
    """Ensure the actual Ed25519 manifest fails on altered bytes."""
    base = folder / "signed"
    base.mkdir()
    for name in ("firmware.ota.bin", "ota-compatibility.json",
                 "ota-compatibility.sig.json"):
        shutil.copyfile(ROOT / module.REL / name, base / name)
    module.verify_signed_image(base)
    total = 1
    file_path = base / "firmware.ota.bin"
    binary = file_path.read_bytes()
    file_path.write_bytes(binary[:-1] + bytes([binary[-1] ^ 1]))
    total += reject(lambda: module.verify_signed_image(base))
    file_path.write_bytes(binary)
    signature = base / "ota-compatibility.sig.json"
    record = json.loads(signature.read_text())
    record["signature_base64"] = "AAAA"
    signature.write_text(json.dumps(record))
    return total + reject(lambda: module.verify_signed_image(base))


def current_cases(module):
    """Verify signed OTA, real QA and user evidence without any device call."""
    result = module.audit()
    assert result["candidate"] == "0.115.423-dev"
    assert result["signed_ota_sha256"].startswith("00791ca4")
    assert result["host_qa"]["total"] == 469
    assert result["historical_24_category_summary"] == {
        "FOUND": 8, "PARTIAL": 7, "MISSING": 9}
    assert result["423_version_sealed_proof_rows"] == 0
    assert result["formal_owner_release_approval"] is False
    assert result["firmware_release_promotable"] is False
    assert result["new_ota_attempts"] == 0
    return 1


def main():
    """Run tampering cases and live-file read-only audit with --help."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = audit_module()
    total = policy_cases(module) + owner_cases(module)
    total += matrix_cases(module)
    with TemporaryDirectory(prefix="usp-qr423-release-test-") as directory:
        folder = Path(directory)
        total += json_cases(module, folder)
        total += signed_cases(module, folder)
    total += current_cases(module)
    logger.info("QR423_RELEASE_EVIDENCE_NATIVE=PASS cases={} "
                "device_contacted=False release_approved=False", total)


if __name__ == "__main__":
    main()
