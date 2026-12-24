#!/usr/bin/env python3
"""Read-only validator for the QR423 draft 24-part release proof contract."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/0.115.423-dev-qr-preview-20261113-0312"
DEFAULT = BASE / "PRIVATE-QR423-24-PROOF-CONTRACT-NO-GO.json"


def load_auditor():
    """Reuse version-bound Ed25519 and evidence checks without writing."""
    source = ROOT / "tests/firmware-423-release-evidence-audit.py"
    spec = importlib.util.spec_from_file_location("qr423contract_audit", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compare_rows(contract, original):
    """Do not promote an analog to accepted .423 proof by editing JSON."""
    rows = contract["rows"]
    expected = original["proof_rows"]
    if len(rows) != len(expected) or len(rows) != 24:
        raise ValueError("The release contract must contain all 24 rows")
    for index, (row, saved) in enumerate(zip(rows, expected), 1):
        criteria = row.get("423_required_criterion")
        upgrade = row.get("evidence_upgrade_requires")
        if (row.get("sequence") != index
                or row.get("historical_category") != saved["historical_415_label"]
                or row.get("analogy_status") != saved["status"]
                or row.get("analogy_path") != saved["423_analog_path"]
                or row.get("analogy_sha256") != saved["sha256"]
                or row.get("423_version_sealed") is not False
                or row.get("423_release_proof_status") != "NOT_ATTESTED"
                or not isinstance(criteria, str) or len(criteria) < 25
                or not isinstance(upgrade, str) or len(upgrade) < 45):
            raise ValueError(f"Unsafe/mismatched proof contract row: {index}")
    return len(rows)


def check_gates(contract):
    """Refuse silent upgrading of release, browser or owner consent flags."""
    flags = (
        "real_browser_acceptance_executed_for_423",
        "wifi_change_edge_case_tested",
        "independent_optical_capture",
        "reproduced_build_hash_equal",
        "release_owner_consent_423",
        "explicit_release_apply_approved_423",
        "may_accept_release",
        "may_use_ota_authorization_as_release_authorization",
    )
    if any(contract.get(name) is not False for name in flags):
        raise ValueError("Formal release gate cannot be silently changed")
    for key in ("no_device_contact", "no_ota", "no_uart",
                "no_release_metadata_changes"):
        if contract.get(key) is not True:
            raise ValueError(f"Read-only provenance flag altered: {key}")
    if contract.get("real_423_version_sealed_proof_count") != 0:
        raise ValueError("No .423 proof row is independently sealed")


def check_provenance(contract, auditor):
    """Bind the draft exactly to original saved QA, SDK and owner files."""
    audit = auditor.read_json(
        BASE / "qr423-release-evidence-posthost470.json")
    packet = BASE / "PRIVATE-QR423-RELEASE-REVIEW-NO-APPROVAL.json"
    sdk = auditor.read_json(
        BASE / "sdkconfig-buildtree-provenance-unsealed.json")
    expected = (
        ("audit_sha256", BASE / "qr423-release-evidence-posthost470.json"),
        ("review_packet_sha256", packet),
        ("sdkconfig_unsealed_metadata_sha256",
         BASE / "sdkconfig-buildtree-provenance-unsealed.json"),
        ("original_owner_report_sha256",
         BASE / "owner-qr423-visual-feedback-20261113.json"),
    )
    for key, path in expected:
        if contract.get(key) != auditor.verified_file(path):
            raise ValueError(f"Saved proof digest mismatch: {key}")
    if (sdk["version_specific_formal_release_proof_accepted"] is not False
            or contract.get("sdkconfig_unsealed_snapshot_sha256")
            != auditor.verified_file(BASE / "sdkconfig-buildtree-20261113-unsealed.json")
            or audit["423_version_sealed_proof_rows"] != 0):
        raise ValueError("Unsealed SDK candidate cannot become proof")
    return audit


def check_contract(contract, auditor):
    """Validate fixed target, source identity and all blocked proof rows."""
    required = {
        "schema": "usp-qr423-24-proof-contract-v1",
        "status": "DRAFT_24_CATEGORY_REQUIREMENTS_NO_GO",
        "target_version": "0.115.423-dev",
        "installed_version_readonly": "0.115.423-dev",
        "accepted_rollback": "0.115.414-dev",
        "historical_reference_only": "0.115.415-dev",
        "required_proof_count": 24,
        "original_owner_qr_verbatim": "Все работает",
    }
    for name, value in required.items():
        if contract.get(name) != value:
            raise ValueError(f"Wrong QR423 proof contract field: {name}")
    check_gates(contract)
    original = check_provenance(contract, auditor)
    if contract.get("existing_analogs") != original["historical_24_category_summary"]:
        raise ValueError("Historical category counts mismatch")
    if contract.get("signed_firmware_ota_sha256") != original["signed_ota_sha256"]:
        raise ValueError("Signed QR423 OTA reference differs")
    return compare_rows(contract, original)


def main():
    """Report strict validation result without creating approval records."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args()
    auditor = load_auditor()
    document = auditor.read_json(args.contract)
    rows = check_contract(document, auditor)
    logger.info("QR423_PROOF_CONTRACT=PASS rows={} "
                "sealed=0 release_NO_GO=True contact=False", rows)


if __name__ == "__main__":
    main()
