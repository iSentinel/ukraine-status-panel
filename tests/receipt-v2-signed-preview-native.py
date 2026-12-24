#!/usr/bin/env python3
"""Test the signed V2 preview with disposable review keys only."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load(name, path):
    """Import a local verifier without calling its CLI entry point."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(call):
    """Require a changed approval or missing stage to fail closed."""
    try:
        call()
    except (ValueError, OSError, KeyError, TypeError):
        return
    raise AssertionError("Invalid receipt passed the signed preview")


def original_bytes():
    """Protect all six production targets, not only the main checkpoint."""
    atomic = load("usp_signed_test_atomic", ROOT / "scripts/receipt_v2_atomic.py")
    return {name: (ROOT / name).read_bytes() if (ROOT / name).exists()
            else None for name in atomic.TARGETS}


def positive(preview, reviewer, folder):
    """Simulate an independently signed review entirely in temporary files."""
    auth, approval, original = reviewer.fixture(
        folder, reviewer.module()
    )
    report = preview.preview(auth, approval)
    assert report["status"] == "SIGNED_PREVIEW_ONLY_NOT_APPLIED"
    assert report["proof_files"] == 24
    assert report["real_r3_mappings"] == 6
    assert len(report["coordinated_targets"]) == 6
    assert ".work-state/actions.log" in report["coordinated_targets"]
    assert "accepted_version" in report["would_change_fields"]
    assert not report["production_apply_available"]
    assert not report["state_or_device_modified"]
    return auth, approval, original


def negative_claims(preview, auth, approval, original):
    """Reject forged signed claims and missing trust documents."""
    for name, value in (
        ("release_version", "0.115.416-dev"),
        ("status", "HARDWARE_ACCEPTED"),
        ("decision", "REJECT"),
        ("receipt_sha256", "0" * 64),
        ("reviewer_id", "anonymous"),
        ("signature_b64", "AA=="),
    ):
        changed = deepcopy(original)
        changed[name] = value
        approval.write_text(json.dumps(changed) + "\n")
        reject(lambda: preview.preview(auth, approval))
    approval.write_text(json.dumps(original) + "\n")
    reject(lambda: preview.preview(auth.parent / "missing.json", approval))
    reject(lambda: preview.preview(auth, auth.parent / "missing.json"))
    return 8


def negative_contract(preview, auth, approval):
    """Reject incomplete proof results even after a valid review."""
    valid = preview.verified_source()
    for key, new_value in (
        ("status", "HARDWARE_ACCEPTED"),
        ("proof_files", 23),
        ("verified_paths", 5),
        ("accepted_before", "0.115.415-dev"),
    ):
        changed = dict(valid, **{key: new_value})
        adapter = preview.load_module
        def mocked_loader(name, path):
            module = adapter(name, path)
            if path.name == "receipt-v2-adapter.py":
                module.preview = lambda: changed
            return module
        with patch.object(preview, "load_module", side_effect=mocked_loader):
            reject(lambda: preview.preview(auth, approval))
    return 4


def wrong_transaction_file_list(preview, auth, approval):
    """Reject a planner that silently omits the action log target."""
    valid = preview.verified_source()
    original_loader = preview.load_module

    def mismatched_loader(name, path):
        module = original_loader(name, path)
        if path.name == "receipt-v2-transition.py":
            calculate = module.compute_transition

            def five_files(plan):
                result = calculate(plan)
                result["atomic_file_set"] = result["atomic_file_set"][:-1]
                return result

            module.compute_transition = five_files
        return module

    with patch.object(preview, "load_module", side_effect=mismatched_loader):
        reject(lambda: preview.verified_transition(valid))
    return 1


def main():
    """Run signature and proof failures while preserving production bytes."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    preview = load(
        "usp_signed_preview_test", ROOT / "scripts/receipt_v2_signed_preview.py"
    )
    reviewer = load(
        "usp_signed_review_fixture", ROOT / "tests/receipt-v2-review-native.py"
    )
    before = original_bytes()
    with TemporaryDirectory(prefix="usp-signed-v2-review-") as tmp:
        folder = Path(tmp)
        auth, approval, source = positive(preview, reviewer, folder)
        denied = negative_claims(preview, auth, approval, source)
        denied += negative_contract(preview, auth, approval)
        denied += wrong_transaction_file_list(preview, auth, approval)
    assert original_bytes() == before
    logger.info("RECEIPT_V2_SIGNED_PREVIEW_NATIVE=PASS positive=1 "
                "rejected={} production_unchanged=true", denied)


if __name__ == "__main__":
    main()

