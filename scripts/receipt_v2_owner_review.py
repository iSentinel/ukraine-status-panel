#!/usr/bin/env python3
"""Verify or manually record owner approval for the frozen .415 receipt.

Owner approval is deliberately NOT an independent signature. Default
inspection is read-only. Recording consent requires a separate operator
command with the exact original receipt and packet SHA256 values.
"""

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
STAGE = ROOT / "artifacts/release-reconciliation-20261105-r1"
POLICY = ROOT / ".work-state/release-approval-policy.json"
APPROVAL = ROOT / ".work-state/receipt-v2-owner-approval.json"
DRAFT = STAGE / "reconciliation-receipt-draft.json"
PACKET = STAGE / "independent-review-kit-20261105.tar.gz"
VERSION = "0.115.415-dev"
OWNER = "iSentinel"
DRAFT_SHA = "a2412a570f06aeaf6da0cfc50db1cfc6e15cc9288832d4514a21fbab5c1aec4e"
PACKET_SHA = "ee07627db447d7cae14cd8ee62dfcd33b84fc4f6dfb81cb0367ffbff21b04fcf"
PHRASE = "I APPROVE 0.115.415-dev AS OWNER"


def require(condition, message):
    """Stop rather than silently accepting missing evidence or consent."""
    if not condition:
        raise ValueError(message)


def ordinary_json(path):
    """Read a JSON object from an ordinary, non-symlinked file."""
    require(path.is_file() and not path.is_symlink(), f"Missing file: {path}")
    result = json.loads(path.read_text())
    require(isinstance(result, dict), "Expected JSON object")
    return result


def policy():
    """Require the explicitly configured owner policy, without fallbacks."""
    data = ordinary_json(POLICY)
    expected = {
        "schema": "usp-release-approval-policy-v1",
        "default_mode": "owner", "owner_login": OWNER,
        "owner_record": ".work-state/receipt-v2-owner-approval.json",
        "independent_signed_mode": "optional",
        "manual_owner_approval_required": True,
        "supported_release": VERSION, "proof_files_required": 24,
    }
    require(data == expected, "Release approval policy is not recognized")
    return data


def source_proof():
    """Check frozen hashes and all 24 physical proofs with the real adapter."""
    policy()
    require(DRAFT.is_file() and not DRAFT.is_symlink(), "Missing draft")
    require(PACKET.is_file() and not PACKET.is_symlink(), "Missing packet")
    require(sha256(DRAFT.read_bytes()).hexdigest() == DRAFT_SHA,
            "Original receipt checksum differs")
    require(sha256(PACKET.read_bytes()).hexdigest() == PACKET_SHA,
            "Original evidence packet checksum differs")
    spec = importlib.util.spec_from_file_location(
        "usp_owner_original_adapter", STAGE / "receipt-v2-adapter.py"
    )
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    evidence = adapter.preview()
    require(evidence["status"] == "DRYRUN_STRICT_V2_NOT_APPLIED",
            "Real physical evidence did not pass")
    require(evidence["proof_files"] == 24 and evidence["verified_paths"] == 6,
            "Original evidence mapping differs")
    return evidence


def verified_approval(approval_path=APPROVAL):
    """Bind explicit owner consent to the original .415 evidence and version."""
    evidence = source_proof()
    approval = ordinary_json(Path(approval_path))
    fields = {
        "schema": "usp-receipt-v2-owner-approval-v1",
        "approval_mode": "owner", "release_version": VERSION,
        "decision": "APPROVE_RECEIPT_V2_PROMOTION",
        "owner_login": OWNER, "receipt_sha256": DRAFT_SHA,
        "packet_sha256": PACKET_SHA, "reviewed_proof_files": 24,
        "independently_signed": False,
        "review_method": "OWNER_DECLARATION_NOT_INDEPENDENT",
    }
    require(set(approval) == set(fields) | {"approved_at_utc"},
            "Unexpected owner approval fields")
    require(all(approval[key] == value for key, value in fields.items()),
            "Owner approval fields or proof hashes differ")
    stamp = approval["approved_at_utc"]
    require(isinstance(stamp, str), "Approval timestamp must be text")
    approved = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(approved.utcoffset() == timedelta(0), "Approval time must be UTC")
    prepared = datetime.fromisoformat(
        ordinary_json(DRAFT)["prepared_at_utc"].replace("Z", "+00:00")
    )
    deadline = datetime.now(timezone.utc) + timedelta(minutes=5)
    require(prepared <= approved <= deadline,
            "Owner approval time is not valid")
    return {"status": "OWNER_APPROVAL_VERIFIED_NOT_APPLIED",
            "approval_mode": "owner", "release_version": VERSION,
            "owner_login": OWNER, "receipt_sha256": DRAFT_SHA,
            "approval_sha256": sha256(Path(approval_path).read_bytes()).hexdigest(),
            "proof_files": evidence["proof_files"],
            "independently_signed": False, "release_promoted": False}


def record(args):
    """Write an owner approval only from a separate, explicit operator action."""
    require(args.confirm_version == VERSION, "Exact version required")
    require(args.confirm_receipt_sha256 == DRAFT_SHA,
            "Exact receipt hash confirmation required")
    require(args.confirm_packet_sha256 == PACKET_SHA,
            "Exact packet hash confirmation required")
    require(args.owner_statement == PHRASE, "Explicit owner statement required")
    source_proof()
    require(not APPROVAL.exists() and not APPROVAL.is_symlink(),
            "Approval already exists; do not replace it")
    result = {
        "schema": "usp-receipt-v2-owner-approval-v1",
        "approval_mode": "owner", "release_version": VERSION,
        "decision": "APPROVE_RECEIPT_V2_PROMOTION",
        "owner_login": OWNER, "receipt_sha256": DRAFT_SHA,
        "packet_sha256": PACKET_SHA, "reviewed_proof_files": 24,
        "independently_signed": False,
        "review_method": "OWNER_DECLARATION_NOT_INDEPENDENT",
        "approved_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with os.fdopen(os.open(APPROVAL, flags, 0o600), "w") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return verified_approval()


def arguments():
    """Explain the separate inspection and manual consent modes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record-approval", action="store_true")
    parser.add_argument("--confirm-version")
    parser.add_argument("--confirm-receipt-sha256")
    parser.add_argument("--confirm-packet-sha256")
    parser.add_argument("--owner-statement")
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main():
    """Keep the default read-only and report true authorization state."""
    args = arguments()
    try:
        report = record(args) if args.record_approval else verified_approval()
    except (ValueError, OSError, TypeError, KeyError) as error:
        if args.record_approval:
            logger.error("OWNER_APPROVAL=BLOCKED {}", error)
            raise SystemExit(2) from error
        report = {"status": "BLOCKED_OWNER_APPROVAL",
                  "reason": str(error), "release_promoted": False}
    if args.output:
        with args.output.open("x") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    logger.info("OWNER_APPROVAL={}", report["status"])


if __name__ == "__main__":
    main()
