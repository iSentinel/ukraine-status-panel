#!/usr/bin/env python3
"""Verify reviewed Ed25519 receipt approval; never apply a release."""

import argparse
import base64
import binascii
from hashlib import sha256
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
DRAFT = "artifacts/release-reconciliation-20261105-r1/reconciliation-receipt-draft.json"
AUTHORITY = Path("/etc/ukraine-status-panel/receipt-v2-review-authority.json")
APPROVAL = ".work-state/receipt-v2-signed-approval.json"
FIELDS = (
    "schema", "release_version", "decision", "receipt_sha256",
    "reviewer_id", "reviewed_at_utc",
)


def require(condition, message):
    """Stop on missing trust, mismatched evidence or unsupported formats."""
    if not condition:
        raise ValueError(message)


def load_json(path):
    """Reject symbolic links and require ordinary JSON objects."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or unsafe review document: {path.name}")
    result = json.loads(path.read_text())
    require(isinstance(result, dict), "Review document is not an object")
    return result


def canonical(approval):
    """Serialize the exact reviewed decision without its signature field."""
    require(set(approval) == set(FIELDS) | {"signature_b64"},
            "Approval document fields do not match the signed contract")
    payload = {key: approval[key] for key in FIELDS}
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def check_trust_authority(path):
    """Trust only system-owned keys outside the mutable project tree."""
    path = Path(path)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Reviewer trust path must not contain a symbolic link")
    if not path.is_file() or not path.parent.is_dir():
        raise ValueError("System reviewer authority is not provisioned")
    file_info, directory = os.stat(path), os.stat(path.parent)
    if file_info.st_uid != 0 or directory.st_uid != 0:
        raise ValueError("System reviewer authority must be root-owned")
    if (file_info.st_mode | directory.st_mode) & 0o022:
        raise ValueError("System reviewer authority must not be writable by others")


def public_key(authority, reviewer):
    """Use only a reviewer listed in the preinstalled trust authority."""
    require(authority.get("schema") == "usp-receipt-v2-trust-v1",
            "No valid preapproved trust authority")
    allowed = authority.get("authorized_reviewers")
    require(isinstance(allowed, list) and reviewer in allowed,
            "Reviewer is not authorized")
    pem = authority.get("public_key_pem")
    require(isinstance(pem, str), "No trusted public key")
    key = serialization.load_pem_public_key(pem.encode())
    require(isinstance(key, Ed25519PublicKey), "Review key must be Ed25519")
    return key



def checked_utc(value, label):
    """Reject non-UTC, missing, and malformed approval timestamps."""
    require(isinstance(value, str) and bool(value.strip()),
            f"{label} is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{label} is malformed") from error
    require(parsed.tzinfo is not None and
            parsed.utcoffset() == timedelta(0),
            f"{label} must contain a UTC offset")
    return parsed.astimezone(timezone.utc)


def verify_review_time(draft, approval):
    """Require a real reviewer and a recent, post-evidence UTC decision."""
    name = approval.get("reviewer_id")
    require(isinstance(name, str) and 1 <= len(name) <= 128 and
            name == name.strip() and all(ord(char) >= 32 for char in name),
            "Review identity is missing or invalid")
    prepared = checked_utc(draft.get("prepared_at_utc"), "Receipt timestamp")
    reviewed = checked_utc(approval.get("reviewed_at_utc"), "Review timestamp")
    require(reviewed >= prepared, "Review predates the prepared evidence")
    require(reviewed <= datetime.now(timezone.utc) + timedelta(minutes=5),
            "Review timestamp is in the future")


def signed_details(draft, approval, source_bytes):
    """Bind an approval to the exact 24-proof draft and .415 release."""
    require(draft.get("schema") == "usp-hardware-readonly-proof-v2-draft",
            "Unknown draft receipt format")
    require(draft.get("status") == "PRESEAL_DRAFT_NOT_ACCEPTED",
            "Draft state changed unexpectedly")
    require(len(draft.get("proof_sha256", {})) == 24,
            "Expected 24 genuine proof file hashes")
    require(approval["schema"] == "usp-receipt-v2-approval-ed25519-v1",
            "Unsupported approval schema")
    require(approval["decision"] == "APPROVE_RECEIPT_V2_PROMOTION",
            "Missing explicit acceptance decision")
    require(approval["release_version"] == draft["release_version"] ==
            "0.115.415-dev", "Version does not match receipt")
    require(approval["receipt_sha256"] == sha256(source_bytes).hexdigest(),
            "Approved receipt bytes do not match")
    verify_review_time(draft, approval)


def verify(root, authority_path, approval_path, draft_path):
    """Read and verify, without permitting a checkpoint modification."""
    root = Path(root).resolve()
    if Path(authority_path) == AUTHORITY:
        check_trust_authority(AUTHORITY)
    authority = load_json(Path(authority_path))
    approval = load_json(Path(approval_path))
    draft_path = Path(draft_path)
    require(not draft_path.is_symlink(), "Receipt is a symbolic link")
    receipt_bytes = draft_path.read_bytes()
    draft = json.loads(receipt_bytes)
    signed_details(draft, approval, receipt_bytes)
    key = public_key(authority, approval["reviewer_id"])
    try:
        signature = base64.b64decode(approval["signature_b64"], validate=True)
        key.verify(signature, canonical(approval))
    except (InvalidSignature, binascii.Error, ValueError) as error:
        raise ValueError("Approval signature verification failed") from error
    require(root.is_dir(), "Project root is unavailable")
    return {
        "status": "SIGNED_REVIEW_VERIFIED_NOT_APPLIED",
        "release_version": approval["release_version"],
        "proof_files": 24,
        "reviewer_id": approval["reviewer_id"],
        "receipt_sha256": approval["receipt_sha256"],
        "device_contact": False,
        "release_promoted": False,
    }


def main():
    """Require a provisioned trust key and signed approval, not self-approval."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        result = verify(ROOT, AUTHORITY, ROOT / APPROVAL, ROOT / DRAFT)
    except (ValueError, OSError, KeyError, TypeError) as error:
        logger.error("RECEIPT_V2_REVIEW=BLOCKED {}", error)
        raise SystemExit(2) from error
    logger.info("RECEIPT_V2_REVIEW={} proofs={}",
                result["status"], result["proof_files"])


if __name__ == "__main__":
    main()

