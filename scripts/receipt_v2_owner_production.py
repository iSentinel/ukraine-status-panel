#!/usr/bin/env python3
"""Safely accept an already qualified firmware using explicit owner consent.

Default inspection is read-only. A local owner declaration is not a digital
signature and must never be represented as independent approval. The same
six-file atomic journal, backups and explicit recovery are retained.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
from pathlib import Path

from loguru import logger

from receipt_v2_owner_payload import build as build_payload
from receipt_v2_owner_review import (
    APPROVAL, DRAFT_SHA, PACKET_SHA, OWNER, ROOT, VERSION,
    policy, verified_approval,
)
from receipt_v2_production import (
    checked_identity, load, recover_transaction, snapshot, transaction,
)

OWNER_MODE = "owner"


def require(condition, message):
    """Refuse an operation if any part of owner consent is missing."""
    if not condition:
        raise ValueError(message)


def engine():
    """Reuse the tested crash-safe V2 engine without enabling fixture writes."""
    module = load("usp_owner_production_engine", ROOT / "scripts/receipt_v2_atomic.py")
    checked_identity(module, ROOT)
    return module


def owner_authorization(args):
    """Bind operator's exact confirmations to an existing owner approval."""
    policy()
    result = verified_approval()
    require(args.confirm_version == VERSION, "Exact version confirmation required")
    for expected, received, name in (
        (result["approval_sha256"], args.approval_sha256, "owner approval"),
        (DRAFT_SHA, args.receipt_sha256, "original receipt"),
        (PACKET_SHA, args.packet_sha256, "original evidence packet"),
    ):
        require(isinstance(received, str) and
                hmac.compare_digest(expected, received),
                f"Exact {name} SHA256 confirmation required")
    return result


def authorization(result):
    """Identify owner authorization distinctly in the durable journal."""
    return {
        "approval_mode": OWNER_MODE,
        "owner_login": OWNER,
        "independently_signed": False,
        "approval_sha256": result["approval_sha256"],
        "receipt_sha256": result["receipt_sha256"],
        "packet_sha256": PACKET_SHA,
    }


def apply_real(args):
    """Use the original six-file transaction only after two owner decisions."""
    module = engine()
    approved = owner_authorization(args)
    before = snapshot(ROOT, module)
    require(before[module.TARGETS[0]] is None, "Release already accepted")
    _, desired = build_payload()
    require(snapshot(ROOT, module) == before, "Release changed after preview")
    require(sha256(APPROVAL.read_bytes()).hexdigest() ==
            approved["approval_sha256"], "Owner approval changed during preview")
    stamp = datetime.now(timezone.utc).strftime("owner-%Y%m%dT%H%M%SZ-")
    txid = stamp + approved["approval_sha256"][:12]
    return transaction(module, ROOT, before, desired,
                       authorization(approved), txid)


def recover_real(args):
    """Restore only the matching interrupted owner-approved transaction."""
    module = engine()
    approved = owner_authorization(args)
    return recover_transaction(
        module, ROOT, args.recover_txid, authorization(approved)
    )


def preview():
    """Explain a missing owner decision instead of generating it automatically."""
    try:
        result = verified_approval()
    except (ValueError, OSError, KeyError, TypeError) as error:
        return {
            "status": "BLOCKED_OWNER_APPROVAL", "mode": OWNER_MODE,
            "reason": str(error), "release_promoted": False,
            "independently_signed": False,
        }
    return {
        "status": "OWNER_APPROVAL_VERIFIED_NOT_APPLIED",
        "mode": OWNER_MODE, "owner_login": result["owner_login"],
        "approval_sha256": result["approval_sha256"],
        "receipt_sha256": result["receipt_sha256"],
        "independently_signed": False, "release_promoted": False,
    }


def arguments():
    """Require exact release and three independent hash confirmations."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--recover-txid")
    parser.add_argument("--confirm-version")
    parser.add_argument("--approval-sha256")
    parser.add_argument("--receipt-sha256")
    parser.add_argument("--packet-sha256")
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main():
    """Expose owner inspection, explicit apply or authorized crash recovery."""
    args = arguments()
    try:
        if args.apply:
            operation, value = "APPLY", apply_real(args)
        elif args.recover_txid:
            operation, value = "RECOVER", recover_real(args)
        else:
            operation, value = "INSPECT", preview()
        result = {"status": value, "action": operation} if isinstance(
            value, str) else value
        if args.output:
            with args.output.open("x") as handle:
                json.dump(result, handle, indent=2)
                handle.write("\n")
        logger.info("OWNER_V2_PRODUCTION={} status={}", operation, result["status"])
    except (ValueError, OSError, TypeError, KeyError) as error:
        logger.error("OWNER_V2_PRODUCTION=BLOCKED {}", error)
        raise SystemExit(2) from error


if __name__ == "__main__":
    main()
