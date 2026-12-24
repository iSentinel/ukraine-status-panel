#!/usr/bin/env python3
"""Negative unit cases for QR423 24-proof no-go release contract."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/firmware-423-proof-contract.py"


def load_module():
    """Reuse source-only checks, never execute release apply logic."""
    spec = importlib.util.spec_from_file_location("usp423proofcontract", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(call):
    """Require a forged claim to raise a clear validation failure."""
    try:
        call()
    except (KeyError, ValueError, OSError):
        return 1
    raise AssertionError("Unsafe .423 release proof claim was accepted")


def field_mutations(module, original, auditor):
    """Reject false owner consent, new version and faked physical checks."""
    changes = (
        ("schema", "not-contract"), ("target_version", "0.115.422-dev"),
        ("accepted_rollback", "0.115.423-dev"),
        ("historical_reference_only", "0.115.423-dev"),
        ("required_proof_count", 23),
        ("original_owner_qr_verbatim", "approved release"),
        ("existing_analogs", {"FOUND": 24, "PARTIAL": 0, "MISSING": 0}),
        ("audit_sha256", "0" * 64),
        ("review_packet_sha256", "1" * 64),
        ("sdkconfig_unsealed_snapshot_sha256", "2" * 64),
        ("signed_firmware_ota_sha256", "3" * 64),
        ("real_423_version_sealed_proof_count", 24),
    )
    count = 0
    for name, value in changes:
        bad = deepcopy(original)
        bad[name] = value
        count += reject(lambda: module.check_contract(bad, auditor))
    return count


def flag_mutations(module, original, auditor):
    """Do not elevate browser, signing or release flags by assertion."""
    flags = (
        "real_browser_acceptance_executed_for_423",
        "wifi_change_edge_case_tested", "independent_optical_capture",
        "reproduced_build_hash_equal", "release_owner_consent_423",
        "explicit_release_apply_approved_423", "may_accept_release",
        "may_use_ota_authorization_as_release_authorization",
    )
    count = 0
    for name in flags:
        bad = deepcopy(original)
        bad[name] = True
        count += reject(lambda: module.check_contract(bad, auditor))
    for name in ("no_device_contact", "no_ota", "no_uart",
                 "no_release_metadata_changes"):
        bad = deepcopy(original)
        bad[name] = False
        count += reject(lambda: module.check_contract(bad, auditor))
    return count


def row_mutations(module, original, auditor):
    """Refuse 23-row and false 24-row attestations."""
    cases = (
        ("sequence", 999), ("analogy_status", "PARTIAL"),
        ("423_release_proof_status", "ACCEPTED"),
        ("423_version_sealed", True),
        ("historical_category", "replaced historical claim"),
        ("analogy_sha256", "f" * 64),
        ("analogy_path", "artifacts/fake"),
        ("423_required_criterion", ""),
    )
    count = 0
    for key, value in cases:
        bad = deepcopy(original)
        bad["rows"][0][key] = value
        count += reject(lambda: module.check_contract(bad, auditor))
    short = deepcopy(original)
    short["rows"].pop()
    return count + reject(lambda: module.check_contract(short, auditor))


def parser_mutations(module, folder):
    """Reject duplicate keys, nonfinite JSON and symlinked contracts."""
    auditor = module.load_auditor()
    path = folder / "edited.json"
    total = 0
    for value in ('{"target_version":"0","target_version":"1"}',
                  '{"bad":NaN}', "[]"):
        path.write_text(value)
        total += reject(lambda: auditor.read_json(path))
    path.write_text('{"status":"intentionally altered"}')
    shortcut = folder / "alias.json"
    shortcut.symlink_to(path)
    return total + reject(lambda: auditor.read_json(shortcut))


def main():
    """Run purely in-memory negative cases and report count."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_module()
    auditor = module.load_auditor()
    original = auditor.read_json(module.DEFAULT)
    assert module.check_contract(original, auditor) == 24
    total = 1
    total += field_mutations(module, original, auditor)
    total += flag_mutations(module, original, auditor)
    total += row_mutations(module, original, auditor)
    with TemporaryDirectory(prefix="usp423-proof-negative-") as path:
        total += parser_mutations(module, Path(path))
    logger.info("QR423_24_PROOF_CONTRACT_NATIVE=PASS cases={} "
                "release_approval=False physical_contact=False", total)


if __name__ == "__main__":
    main()
