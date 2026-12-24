#!/usr/bin/env python3
"""Reject invalid UTC review dates even when an Ed25519 signature is genuine."""

import argparse
import base64
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
DRAFT = ROOT / ("artifacts/release-reconciliation-20261105-r1/"
                "reconciliation-receipt-draft.json")


def load():
    """Load the production verifier without running its command line."""
    source = ROOT / "scripts/receipt_v2_review.py"
    spec = importlib.util.spec_from_file_location("usp_signed_utc", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def trust(folder, secret):
    """Install only a throwaway public key in the temporary test folder."""
    public = secret.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    path = folder / "public.json"
    path.write_text(json.dumps({
        "schema": "usp-receipt-v2-trust-v1",
        "authorized_reviewers": ["unit-tester"],
        "public_key_pem": public.decode(),
    }) + "\n")
    return path


def signed_claim(checker, secret, timestamp, identity="unit-tester"):
    """Sign exactly the test claim so a refusal must be about its contents."""
    data = {
        "schema": "usp-receipt-v2-approval-ed25519-v1",
        "release_version": "0.115.415-dev",
        "decision": "APPROVE_RECEIPT_V2_PROMOTION",
        "receipt_sha256": sha256(DRAFT.read_bytes()).hexdigest(),
        "reviewer_id": identity,
        "reviewed_at_utc": timestamp,
        "signature_b64": "",
    }
    signature = secret.sign(checker.canonical(data))
    data["signature_b64"] = base64.b64encode(signature).decode()
    return data


def check_claim(checker, folder, public, secret, timestamp, identity=None):
    """Validate a truly signed claim rather than corrupting its signature."""
    data = signed_claim(checker, secret, timestamp,
                        identity if identity is not None else "unit-tester")
    approval = folder / "approval.json"
    approval.write_text(json.dumps(data) + "\n")
    return checker.verify(folder, public, approval, DRAFT)


def negative_cases(checker, folder, public, secret):
    """Reject missing offset, old dates, future dates and invalid identities."""
    now = datetime.now(timezone.utc)
    invalid = (
        ("not-a-date", None),
        ("2026-11-05T12:00:00", None),
        ("2026-11-05T12:00:00+02:00", None),
        ("2026-10-31T00:00:00Z", None),
        ((now + timedelta(hours=2)).isoformat(), None),
        (now.isoformat(), ""),
        (now.isoformat(), " leading-space"),
        (now.isoformat(), "line\nfeed"),
    )
    for timestamp, identity in invalid:
        try:
            check_claim(checker, folder, public, secret, timestamp, identity)
        except ValueError:
            continue
        raise AssertionError(f"Invalid signed claim accepted: {timestamp!r}")
    return len(invalid)


def main():
    """Verify genuine cryptographic signatures without saving private keys."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checker = load()
    with TemporaryDirectory(prefix="usp-review-timestamp-") as name:
        folder = Path(name)
        secret = Ed25519PrivateKey.generate()
        public = trust(folder, secret)
        approved = check_claim(
            checker, folder, public, secret,
            datetime.now(timezone.utc).isoformat()
        )
        assert approved["status"] == "SIGNED_REVIEW_VERIFIED_NOT_APPLIED"
        rejected = negative_cases(checker, folder, public, secret)
    logger.info("RECEIPT_V2_SIGNED_UTC=PASS positive=1 refused={} "
                "private_key_persisted=false", rejected)


if __name__ == "__main__":
    main()

