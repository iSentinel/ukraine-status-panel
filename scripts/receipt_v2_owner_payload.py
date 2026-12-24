#!/usr/bin/env python3
"""Prepare the six original receipt-v2 acceptance files for owner approval.

The original independent-signed payload remains available unchanged.
This module never writes a production checkpoint or contacts hardware.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load(name, path):
    """Load an existing validated helper without running its command line."""
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def modules():
    """Reuse original proofs, payload calculation and safe transaction targets."""
    scripts = ROOT / "scripts"
    return (
        load("usp_owner_review_payload", scripts / "receipt_v2_owner_review.py"),
        load("usp_owner_source_payload", scripts / "receipt_v2_signed_preview.py"),
        load("usp_owner_base_payload", scripts / "receipt_v2_payload_preview.py"),
        load("usp_owner_atomic_payload", scripts / "receipt_v2_atomic.py"),
    )


def owner_receipt(approved, timestamp):
    """Clearly label owner consent without claiming independent signing."""
    return {
        "schema": "usp-hardware-accepted-v2-owner-v1",
        "version": "0.115.415-dev",
        "status": "HARDWARE_ACCEPTED_V2",
        "approval_mode": "owner",
        "independently_signed": False,
        "accepted_at": timestamp,
        "owner_login": approved["owner_login"],
        "source_receipt_sha256": approved["receipt_sha256"],
        "owner_approval_sha256": approved["approval_sha256"],
        "original_evidence_files": 24,
    }


def candidate_state(state, approved):
    """Keep original history and counters while labeling owner acceptance."""
    state["release_approval_policy"] = {
        "mode": "owner", "independently_signed": False,
        "owner_login": approved["owner_login"],
        "approval_sha256": approved["approval_sha256"],
        "receipt_sha256": approved["receipt_sha256"],
    }
    state["current_stage"] = "415-ACCEPTED-OWNER-V2"
    state["current_task_status"] = "HARDWARE_ACCEPTED_415_OWNER_V2"
    state["current_task"] = (
        "0.115.415-dev accepted after owner-declared review of 24 "
        "original proofs, with no independent Ed25519 signature. "
        "Original Build1/OTA1 are 1/1, next Spotify/Shelly work remains staged."
    )
    return state


def evidence_verified(source):
    """Recheck the exact physical proof chain and original V2 transition."""
    adapter = source.verified_source()
    source.verified_transition(adapter)
    if adapter["proof_files"] != 24 or adapter["verified_paths"] != 6:
        raise ValueError("Original physical evidence is incomplete")


def build():
    """Create six fully derived in-memory files for atomic owner acceptance."""
    owner, source, base, engine = modules()
    approved = owner.verified_approval()
    evidence_verified(source)
    manifest, state = base.manifest_and_state()
    candidate_state(state, approved)
    manifest["approval_mode"] = "owner"
    manifest["independently_signed"] = False
    stamp = datetime.now(timezone.utc).isoformat()
    state["updated_at"] = stamp
    current, actions = base.output_history(state, stamp)
    owner_state = base.owner_record(state, stamp)
    contents = (
        base.encoded(owner_receipt(approved, stamp)),
        base.encoded(manifest), base.encoded(state), current,
        base.encoded(owner_state), actions,
    )
    if len(engine.TARGETS) != len(contents) or len(contents) != 6:
        raise ValueError("Owner approval must cover exactly six files")
    if state["accepted_version"] != manifest["version"]:
        raise ValueError("Accepted release versions do not match")
    return approved, dict(zip(engine.TARGETS, contents))


def preview():
    """Produce SHA256 hashes without changing any accepted pointer."""
    approved, files = build()
    return {
        "status": "OWNER_SIX_FILE_PREVIEW_NOT_APPLIED",
        "mode": "owner",
        "signed_independently": False,
        "release": "0.115.415-dev",
        "owner_login": approved["owner_login"],
        "approval_sha256": approved["approval_sha256"],
        "receipt_sha256": approved["receipt_sha256"],
        "files": {name: sha256(blob).hexdigest()
                  for name, blob in files.items()},
        "production_files_modified": False,
        "device_contact": False,
    }


def main():
    """Expose optional exclusive JSON output for a read-only owner preview."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = preview()
    except (ValueError, OSError, KeyError, TypeError) as error:
        logger.error("OWNER_PAYLOAD=BLOCKED {}", error)
        raise SystemExit(2) from error
    if args.output:
        with args.output.open("x") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    logger.info("OWNER_PAYLOAD={} files=6", report["status"])


if __name__ == "__main__":
    main()
