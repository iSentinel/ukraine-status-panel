#!/usr/bin/env python3
"""Guarded signed firmware checkpoint acceptance with explicit recovery.

The default action is read-only. An independent Ed25519 approval, exact
fingerprints and a separate command authorization are required to apply.
No firmware compilation, OTA, network configuration or device action occurs.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import importlib.util
import json
from pathlib import Path

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
STAGE = ROOT / "artifacts/release-reconciliation-20261105-r1"
AUTHORITY = Path("/etc/ukraine-status-panel/receipt-v2-review-authority.json")
APPROVAL = ROOT / ".work-state/receipt-v2-signed-approval.json"
DRAFT = STAGE / "reconciliation-receipt-draft.json"
VERSION = "0.115.415-dev"
ROLLBACK = "0.115.414-dev"


def load(name, path):
    """Import the existing, tested local transaction and review helpers."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def modules():
    """Use the original signed-review and crash-safe journal components."""
    engine = load("usp_production_engine", ROOT / "scripts/receipt_v2_atomic.py")
    review = load("usp_production_review", ROOT / "scripts/receipt_v2_review.py")
    payload = load(
        "usp_production_payload", ROOT / "scripts/receipt_v2_payload_preview.py"
    )
    return engine, review, payload


def require(condition, reason):
    """Reject incomplete authorization before any change to the project."""
    if not condition:
        raise ValueError(reason)


def digest_file(path):
    """Hash only an existing ordinary, non-symlinked file."""
    require(path.is_file() and not path.is_symlink(), "Missing trusted review file")
    return sha256(path.read_bytes()).hexdigest()


def check_confirmation(args, review_result, approval_hash):
    """Bind an explicit operator decision to reviewed bytes and version."""
    require(args.confirm_version == VERSION, "Exact version confirmation required")
    require(args.approval_sha256 is not None, "Approval SHA256 confirmation required")
    require(args.receipt_sha256 is not None, "Receipt SHA256 confirmation required")
    require(
        hmac.compare_digest(args.approval_sha256, approval_hash),
        "Signed approval SHA256 does not match confirmation",
    )
    require(
        hmac.compare_digest(
            args.receipt_sha256, review_result["receipt_sha256"]
        ),
        "Signed receipt SHA256 does not match confirmation",
    )


def verified_review(args, review):
    """Require a real, externally trusted and precisely confirmed signature."""
    result = review.verify(ROOT, AUTHORITY, APPROVAL, DRAFT)
    require(
        result["status"] == "SIGNED_REVIEW_VERIFIED_NOT_APPLIED",
        "Independent approval has not passed verification",
    )
    approval_hash = digest_file(APPROVAL)
    check_confirmation(args, result, approval_hash)
    return result, approval_hash, digest_file(AUTHORITY)


def snapshot(root, engine):
    """Read all six source files with verified safe ancestor paths."""
    return {
        name: engine.read_file(engine.safe_file(root, name))
        for name in engine.TARGETS
    }


def unchanged(engine, root, original):
    """Reject unrelated updates between signing, planning and transaction."""
    require(snapshot(root, engine) == original, "Source changed after preview")


def postcheck(root, engine, desired):
    """Validate all accepted release pointers before finalizing the journal."""
    require(
        snapshot(root, engine) == desired, "Post-commit SHA256 mismatch"
    )
    state_path = root / ".work-state/firmware-progress.json"
    state = json.loads(state_path.read_text())
    owner = json.loads((root / ".work-state/OWNER.json").read_text())
    manifest_path = root / ("artifacts/0.115.415-region-temperature/"
                            "frozen-manifest.json")
    manifest = json.loads(manifest_path.read_text())
    receipt = json.loads(
        (root / "artifacts/0.115.415-region-temperature/hardware/"
         "hardware-accepted-v2-receipt.json").read_text()
    )
    require(
        state["accepted_version"] == owner["accepted_rollback"]
        == manifest["version"] == receipt["version"] == VERSION,
        "Accepted version pointers disagree",
    )
    require(
        state["candidate_415"]["build_attempts"] == 1
        and state["candidate_415"]["ota_attempts"] == 1,
        "Original build/OTA attempt counts changed",
    )


def transaction(engine, root, original, desired, auth, txid):
    """Commit six signed bytes atomically per file under one durable journal."""
    with engine.locked(root):
        engine.require_clean_transactions(root)
        unchanged(engine, root, original)
        before = engine.verify_before(root, desired)
        require(before is not None, "No changes allowed without a new signed review")
        require(before == original, "Concurrent checkpoint change")
        folder = engine.prepare(root, txid, before, desired, authorization=auth)
        try:
            journal = engine.commit_steps(root, folder, desired)
            postcheck(root, engine, desired)
            journal["status"] = "COMMITTED"
            engine.store_json(folder / "journal.json", journal)
        except Exception:
            engine.restore(root, folder)
            raise
    return "COMMITTED"


def checked_identity(engine, root):
    """Allow an actual production operation only on the canonical project."""
    require(root == ROOT and root.is_dir(), "Incorrect production project root")
    require(not root.is_symlink() and not root.parent.is_symlink(),
            "Production path contains a symbolic link")
    try:
        engine.fixture_guard(root)
    except ValueError:
        return
    raise ValueError("Fixture-only write protection was unexpectedly removed")


def apply_real(args):
    """Apply only a signed .415 receipt with explicit hash confirmations."""
    engine, review, payload = modules()
    checked_identity(engine, ROOT)
    signed, approval_hash, authority_hash = verified_review(args, review)
    original = snapshot(ROOT, engine)
    require(original[engine.TARGETS[0]] is None, "Accepted receipt already exists")
    _, desired = payload.build_signed_payload(AUTHORITY, APPROVAL)
    unchanged(engine, ROOT, original)
    require(digest_file(APPROVAL) == approval_hash, "Approval changed during preview")
    require(digest_file(AUTHORITY) == authority_hash, "Trust changed during preview")
    auth = {
        "approval_sha256": approval_hash,
        "receipt_sha256": signed["receipt_sha256"],
        "authority_sha256": authority_hash,
    }
    txid = datetime.now(timezone.utc).strftime("approved-%Y%m%dT%H%M%SZ-")
    txid += approval_hash[:12]
    return transaction(engine, ROOT, original, desired, auth, txid)


def recover_transaction(engine, root, txid, expected):
    """Restore a partially written signed acceptance with a matching journal."""
    require(txid.isascii() and txid.replace("-", "").isalnum(),
            "Invalid recovery identifier")
    with engine.locked(root):
        folder = engine.safe_folder(root, engine.TXNS + "/" + txid)
        require(folder.is_dir() and not folder.is_symlink(),
                "Missing verified transaction journal")
        journal = folder / "journal.json"
        require(journal.is_file() and not journal.is_symlink(),
                "Unsafe recovery journal path")
        record = engine.inspect(root, folder)
        require(record.get("authorization") == expected,
                "Recovery authorization differs from recorded signing")
        require(record.get("status") in (
            "PREPARED", "COMMITTING", "RECOVERED", "COMMITTED"
        ), "Journal status requires investigation")
        return engine.restore(root, folder)


def recover_real(args):
    """Require independent signing again before deliberate production recovery."""
    engine, review, _ = modules()
    checked_identity(engine, ROOT)
    signed, approval_hash, authority_hash = verified_review(args, review)
    expected = {
        "approval_sha256": approval_hash,
        "receipt_sha256": signed["receipt_sha256"],
        "authority_sha256": authority_hash,
    }
    return recover_transaction(engine, ROOT, args.recover_txid, expected)


def preview():
    """Report read-only trust state without generating a private signing key."""
    _, review, _ = modules()
    try:
        checked = review.verify(ROOT, AUTHORITY, APPROVAL, DRAFT)
    except (OSError, ValueError, TypeError, KeyError) as error:
        return {"status": "BLOCKED_INDEPENDENT_APPROVAL",
                "reason": str(error), "production_files_modified": False}
    return {"status": "SIGNED_APPROVAL_VERIFIED_NOT_APPLIED",
            "reviewer_id": checked["reviewer_id"],
            "receipt_sha256": checked["receipt_sha256"],
            "approval_sha256": digest_file(APPROVAL),
            "production_files_modified": False}


def arguments():
    """Expose separate preview, apply and recovery commands with exact hashes."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true",
                      help="Execute reviewed six-file acceptance, no OTA")
    mode.add_argument("--recover-txid",
                      help="Restore one matching incomplete journal explicitly")
    parser.add_argument("--confirm-version", help="Exact version to accept")
    parser.add_argument("--approval-sha256", help="Exact signed approval file hash")
    parser.add_argument("--receipt-sha256", help="Exact reviewed draft hash")
    parser.add_argument("--output", type=Path, help="New exclusive result JSON")
    return parser.parse_args()


def main():
    """Fail closed until external review and all confirmations are provided."""
    args = arguments()
    try:
        if args.apply:
            action, result = "APPLY", apply_real(args)
        elif args.recover_txid:
            action, result = "RECOVER", recover_real(args)
        else:
            action, result = "INSPECT", preview()
        response = {"status": result, "action": action} if isinstance(
            result, str
        ) else result
        if args.output:
            with args.output.open("x") as stream:
                json.dump(response, stream, indent=2)
                stream.write("\n")
        logger.info("V2_PRODUCTION={} result={}", action, response["status"])
    except (ValueError, OSError, TypeError, KeyError) as error:
        logger.error("V2_PRODUCTION=BLOCKED {}", error)
        raise SystemExit(2) from error


if __name__ == "__main__":
    main()
