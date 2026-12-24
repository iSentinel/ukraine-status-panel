#!/usr/bin/env python3
"""Check QR424 release proof audit refuses unsafe or fabricated approvals."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/qr424-release-evidence-audit.py"


def load_audit():
    """Import a read-only verifier without writing real release receipts."""
    spec = spec_from_file_location("qr424_proof_audit", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def must_fail(operation):
    """Require an altered release proof to be rejected, not marked PASS."""
    try:
        operation()
    except (AssertionError, KeyError, ValueError, OSError):
        return 1
    raise AssertionError("Unsafe release evidence was incorrectly accepted")


def break_owner(module):
    """Refuse an unrelated owner approval even when image is signed."""
    original = module.read_json

    def fake(path):
        record = original(path)
        if path == module.APPROVAL:
            record["target_version"] = "0.115.415-dev"
        return record

    with patch.object(module, "read_json", side_effect=fake):
        return must_fail(module.report)


def break_optical(module):
    """Refuse fabricated complete optical results from real partial data."""
    original = module.read_json

    def fake(path):
        record = original(path)
        if path == module.OWNER:
            record["full_owner_retest_matrix"] = "PASS_FULL_10X_5X"
        return record

    with patch.object(module, "read_json", side_effect=fake):
        return must_fail(module.report)


def break_verified_row(module):
    """Refuse a 'verified' status with no actual evidence file."""
    original = list(module.PROOFS)
    original[0] = (1, "OTA exact signed image", module.VERIFIED, None)
    with patch.object(module, "PROOFS", tuple(original)):
        return must_fail(module.rows)


def break_unperformed_uart(module):
    """Refuse invented UART evidence paths for never-performed tests."""
    original = list(module.PROOFS)
    original[20] = (21, "UART final summary", module.MISSING,
                    module.BASE / "ota-transport.exit")
    with patch.object(module, "PROOFS", tuple(original)):
        return must_fail(module.rows)



def break_uart_summary(module):
    """Refuse an altered saved serial byte count."""
    original = module.read_json

    def fake(path):
        record = original(path)
        if path == module.UART / "uart-75s-summary.json":
            record["bytes"] += 1
        return record

    with patch.object(module, "read_json", side_effect=fake):
        return must_fail(module.report)


def break_uart_reboot_evidence(module):
    """Refuse an attestation that hides measured post-open reboot."""
    original = module.read_json

    def fake(path):
        record = original(path)
        if path == module.UART / "uart-75s-owner-reset-observed-technical-evidence.json":
            record["reboot_inferred_from_uptime_drop"] = False
        return record

    with patch.object(module, "read_json", side_effect=fake):
        return must_fail(module.report)


def main():
    """Validate genuine NO_GO and nine fail-closed evidence mutations."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_audit()
    report = module.report()
    assert report["status"] == (
        "NO_GO_OWNER_CONSENT_RECEIVED_PROOFS_INCOMPLETE")
    assert report["may_apply_release"] is False
    assert report["owner_approval_received"] is True
    assert report["status_counts"] == {
        module.VERIFIED: 13, module.PARTIAL: 10, module.MISSING: 1}
    count = 1
    count += break_owner(module)
    count += break_optical(module)
    count += break_verified_row(module)
    count += break_unperformed_uart(module)
    with patch.object(module, "EXPECTED_IMAGE", "0" * 64):
        count += must_fail(module.report)
    with patch.object(module, "verify_build_details",
                      side_effect=ValueError("build missing")):
        count += must_fail(module.report)
    with patch.object(module, "verify_device_details",
                      side_effect=ValueError("physical missing")):
        count += must_fail(module.report)
    count += break_uart_summary(module)
    count += break_uart_reboot_evidence(module)
    assert count == 10
    logger.info("QR424_RELEASE_EVIDENCE_NATIVE=PASS cases={} "
                "approval_received=1 apply_forbidden=1", count)


if __name__ == "__main__":
    main()
