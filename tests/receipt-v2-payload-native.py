#!/usr/bin/env python3
"""Check six-file release payload previews with only temporary signing keys."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load(name, relative):
    """Import a local module without invoking its command-line operation."""
    p = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, p)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot(engine):
    """Read all six original production file contents without writing."""
    return {
        name: sha256((ROOT / name).read_bytes()).hexdigest()
        if (ROOT / name).exists() else None
        for name in engine.TARGETS
    }


def reject(callback):
    """Require an invalid signature to prevent even a preview."""
    try:
        callback()
    except (ValueError, OSError):
        return
    raise AssertionError("Unverified receipt generated a release payload")


def approved_preview(preview, review_fixture, folder, verifier):
    """Use an in-memory Ed25519 private key for one isolated positive case."""
    authority, approval, original = review_fixture.fixture(folder, verifier)
    result = preview.preview(authority, approval)
    assert result["status"] == "SIGNED_SIX_FILE_PAYLOAD_PREVIEW_NOT_APPLIED"
    assert result["accepted_currently"] == "0.115.414-dev"
    assert result["release"] == "0.115.415-dev"
    assert result["files_generated_in_memory"] == 6
    assert len(result["proposed_sha256"]) == 6
    assert ".work-state/actions.log" in result["proposed_sha256"]
    assert all(len(value) == 64 for value in result["proposed_sha256"].values())
    assert result["production_files_written"] == 0
    assert not result["release_accepted"]
    return authority, approval, original


def forged_preview(preview, folder, authority, approval, original):
    """Reject a signed payload whose review decision was changed."""
    claim = dict(original, decision="REJECT")
    approval.write_text(json.dumps(claim) + "\n")
    reject(lambda: preview.preview(authority, approval))
    approval.write_text(json.dumps(original) + "\n")
    reject(lambda: preview.preview(folder / "missing.json", approval))
    return 2


def main():
    """Verify final release bytes can be modeled, never applied."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    engine = load("usp_payload_test_engine", "scripts/receipt_v2_atomic.py")
    preview = load("usp_payload_test", "scripts/receipt_v2_payload_preview.py")
    reviewer = load("usp_payload_test_review", "scripts/receipt_v2_review.py")
    helper = load("usp_payload_test_fixture", "tests/receipt-v2-review-native.py")
    old = snapshot(engine)
    with TemporaryDirectory(prefix="usp-v2-payload-") as directory:
        folder = Path(directory)
        authority, approval, source = approved_preview(
            preview, helper, folder, reviewer
        )
        denied = forged_preview(preview, folder, authority, approval, source)
    assert snapshot(engine) == old
    logger.info("RECEIPT_V2_PAYLOAD_NATIVE=PASS positive=1 rejected={} "
                "production_bytes_unchanged=true", denied)


if __name__ == "__main__":
    main()

