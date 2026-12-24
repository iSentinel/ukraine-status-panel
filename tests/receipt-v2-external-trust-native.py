#!/usr/bin/env python3
"""Require an independently provisioned system trust store for V2 signing."""

import argparse
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
EXTERNAL = Path("/etc/ukraine-status-panel/receipt-v2-review-authority.json")


def load(name, path):
    """Import signing modules without executing approval operations."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rejected(action):
    """Demand refusal of an insecure signing trust path."""
    try:
        action()
    except ValueError:
        return
    raise AssertionError("An unsafe Ed25519 trust path was permitted")


def check_file_policy(review):
    """Verify only root-owned, non-writable-by-others temporary trust data."""
    with TemporaryDirectory(prefix="usp-trust-check-") as folder:
        directory = Path(folder)
        trust = directory / "authority.json"
        trust.write_text("{}\n")
        trust.chmod(0o600)
        review.check_trust_authority(trust)
        trust.chmod(0o666)
        rejected(lambda: review.check_trust_authority(trust))
        trust.chmod(0o600)
        alias = directory / "redirect"
        alias.symlink_to(directory, target_is_directory=True)
        rejected(lambda: review.check_trust_authority(alias / trust.name))
    return 3


def main():
    """Verify secure default paths without provisioning any reviewer key."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    review = load("usp_trust_policy", ROOT / "scripts/receipt_v2_review.py")
    preview = load("usp_trust_preview", ROOT / "scripts/receipt_v2_signed_preview.py")
    assert review.AUTHORITY == EXTERNAL
    assert preview.AUTHORITY == EXTERNAL
    assert not EXTERNAL.is_relative_to(ROOT)
    assert review.APPROVAL == ".work-state/receipt-v2-signed-approval.json"
    verified = check_file_policy(review)
    if EXTERNAL.exists():
        review.check_trust_authority(EXTERNAL)
    logger.info("RECEIPT_V2_EXTERNAL_TRUST=PASS checks={} "
                "production_trust_created=false", verified)


if __name__ == "__main__":
    main()

