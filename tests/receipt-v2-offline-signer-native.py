#!/usr/bin/env python3
"""Verify that the offline signer produces interoperable, guarded approvals."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
DRAFT = ROOT / (
    "artifacts/release-reconciliation-20261105-r1/"
    "reconciliation-receipt-draft.json"
)


def load(name, source):
    """Import the production verifier for independently generated keys."""
    spec = importlib.util.spec_from_file_location(name, ROOT / source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def keys(folder):
    """Use one temporary key that never reaches the production trust store."""
    secret = Ed25519PrivateKey.generate()
    raw = secret.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    path = folder / "reviewer-key.pem"
    path.write_bytes(raw)
    path.chmod(0o600)
    return path, secret


def call(key, output, receipt_hash):
    """Execute the identical documented offline signing entrypoint."""
    return subprocess.run(
        [
            "/root/config/.qa-venv/bin/python3", "-B",
            str(ROOT / "tools/receipt-v2-sign-offline.py"),
            "--draft", str(DRAFT), "--reviewer-id", "external-reviewer",
            "--private-key", str(key),
            "--confirm-draft-sha256", receipt_hash,
            "--output", str(output),
        ],
        capture_output=True, text=True, check=False, timeout=25,
    )


def main():
    """Verify accepted and refused cases without touching the actual release."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    helper = load("usp_offline_key_fixture", "tests/receipt-v2-review-native.py")
    verify = load("usp_offline_key_review", "scripts/receipt_v2_review.py")
    with TemporaryDirectory(prefix="usp-v2-offline-signer-") as temporary:
        folder = Path(temporary)
        key, secret = keys(folder)
        trust, _, _ = helper.fixture(folder, verify)
        document = __import__("json").loads(trust.read_text())
        public = secret.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        document["public_key_pem"] = public.decode()
        document["authorized_reviewers"] = ["external-reviewer"]
        trust.write_text(__import__("json").dumps(document) + "\n")
        receipt_hash = sha256(DRAFT.read_bytes()).hexdigest()
        signed = folder / "reviewer-approval.json"
        good = call(key, signed, receipt_hash)
        assert good.returncode == 0, good.stderr
        assert verify.verify(ROOT, trust, signed, DRAFT)[
            "status"
        ] == "SIGNED_REVIEW_VERIFIED_NOT_APPLIED"
        assert call(key, signed, receipt_hash).returncode == 2
        bad = folder / "bad-hash.json"
        assert call(key, bad, "0" * 64).returncode == 2
        assert not bad.exists()
        key.chmod(0o644)
        unsafe = folder / "bad-perms.json"
        assert call(key, unsafe, receipt_hash).returncode == 2
        assert not unsafe.exists()
    logger.info("RECEIPT_V2_OFFLINE_SIGNER=PASS cases=4 production_writes=0")


if __name__ == "__main__":
    main()
