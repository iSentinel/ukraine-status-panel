#!/usr/bin/env python3
"""Test signed receipt decisions using throwaway Ed25519 keys only."""

import argparse
from datetime import datetime, timezone
import base64
from copy import deepcopy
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


def module():
    """Load the production review verifier without invoking its CLI."""
    path = ROOT / "scripts/receipt_v2_review.py"
    spec = importlib.util.spec_from_file_location("usp_v2_review_native", path)
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    return verifier


def fixture(folder, verifier):
    """Prepare a valid local trust authority without writing a private key."""
    secret = Ed25519PrivateKey.generate()
    public = secret.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    trust = {
        "schema": "usp-receipt-v2-trust-v1",
        "public_key_pem": public.decode(),
        "authorized_reviewers": ["fixture-reviewer"],
    }
    approval = {
        "schema": "usp-receipt-v2-approval-ed25519-v1",
        "release_version": "0.115.415-dev",
        "decision": "APPROVE_RECEIPT_V2_PROMOTION",
        "receipt_sha256": sha256(DRAFT.read_bytes()).hexdigest(),
        "reviewer_id": "fixture-reviewer",
        "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
        "signature_b64": "",
    }
    signature = secret.sign(verifier.canonical(approval))
    approval["signature_b64"] = base64.b64encode(signature).decode()
    auth_path, approval_path = folder / "authority.json", folder / "approval.json"
    auth_path.write_text(json.dumps(trust) + "\n")
    approval_path.write_text(json.dumps(approval) + "\n")
    return auth_path, approval_path, approval


def reject(callback):
    """Require refusal of every forged or inconsistent approval."""
    try:
        callback()
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError("Unsafe approval was accepted")


def negative(verifier, root, auth_path, approval_path, source):
    """Reject changed claim fields, signatures and untrusted reviewers."""
    fields = (
        ("release_version", "0.115.416-dev"),
        ("decision", "REJECT"),
        ("receipt_sha256", "0" * 64),
        ("reviewer_id", "not-authorized"),
        ("schema", "unknown"),
        ("reviewed_at_utc", "modified"),
        ("signature_b64", "AA=="),
    )
    for key, value in fields:
        altered = dict(source, **{key: value})
        approval_path.write_text(json.dumps(altered) + "\n")
        reject(lambda: verifier.verify(root, auth_path, approval_path, DRAFT))
    approval_path.write_text(json.dumps(source) + "\n")
    return len(fields)


def corruptions(verifier, root, auth_path, approval_path):
    """Reject a modified receipt, missing trust and a forged public key."""
    copy = root / "altered-draft.json"
    copy.write_bytes(DRAFT.read_bytes() + b" ")
    reject(lambda: verifier.verify(root, auth_path, approval_path, copy))
    missing = root / "missing-authority.json"
    reject(lambda: verifier.verify(root, missing, approval_path, DRAFT))
    changed = json.loads(auth_path.read_text())
    changed["authorized_reviewers"] = ["someone-else"]
    auth_path.write_text(json.dumps(changed))
    reject(lambda: verifier.verify(root, auth_path, approval_path, DRAFT))
    return 3


def main():
    """Require a genuine signature but leave release and checkpoint intact."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verifier = module()
    protected = (
        ROOT / ".work-state/firmware-progress.json",
        ROOT / "artifacts/0.115.415-region-temperature/frozen-manifest.json",
    )
    original = tuple(sha256(p.read_bytes()).digest() for p in protected)
    with TemporaryDirectory(prefix="usp-receipt-review-") as path:
        folder = Path(path)
        authority, approval, source = fixture(folder, verifier)
        result = verifier.verify(folder, authority, approval, DRAFT)
        assert result["status"] == "SIGNED_REVIEW_VERIFIED_NOT_APPLIED"
        failures = negative(verifier, folder, authority, approval, source)
        failures += corruptions(verifier, folder, authority, approval)
    assert original == tuple(sha256(p.read_bytes()).digest() for p in protected)
    logger.info("RECEIPT_V2_REVIEW_NATIVE=PASS positive=1 rejected={} "
                "private_key_persisted=false checkpoint_unchanged=true",
                failures)


if __name__ == "__main__":
    main()

