#!/usr/bin/env python3
"""Preview exact six-file V2 acceptance bytes after a genuine signed review.

There is no write, apply, key generation, device command or OTA operation.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
STAGE = ROOT / "artifacts/release-reconciliation-20261105-r1"
RELEASE = ROOT / "artifacts/0.115.415-region-temperature"
AUTHORITY = Path("/etc/ukraine-status-panel/receipt-v2-review-authority.json")
APPROVAL = ROOT / ".work-state/receipt-v2-signed-approval.json"


def load(name, path):
    """Import reviewed local code without executing its command line."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, message):
    """Reject a missing release prerequisite before producing bytes."""
    if not condition:
        raise ValueError(message)


def encoded(value):
    """Use stable UTF-8 JSON for each prospective checkpoint file."""
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


def signed_source(authority, approval):
    """Validate independent approval before any candidate serialization."""
    sign = load("usp_payload_signature", ROOT / "scripts/receipt_v2_signed_preview.py")
    result = sign.preview(authority, approval)
    require(result["status"] == "SIGNED_PREVIEW_ONLY_NOT_APPLIED",
            "Authentic signed preview is missing")
    require(result["proof_files"] == 24 and result["real_r3_mappings"] == 6,
            "Original hardware proof qualification differs")
    return result


def manifest_and_state():
    """Derive accepted candidate state from the reviewed legacy calculator."""
    shadow = load("usp_payload_transition", STAGE / "receipt-v2-transition.py")
    legacy = load("usp_payload_legacy", STAGE / "preview-checkpoint-v2.py")
    state = json.loads((ROOT / ".work-state/firmware-progress.json").read_text())
    manifest = legacy.hypothetical_manifest("0.115.415-dev")
    manifest["hardware_qualification_receipt"] = (
        "hardware/hardware-accepted-v2-receipt.json"
    )
    require(state["accepted_version"] == "0.115.414-dev",
            "Accepted rollback was changed")
    require(state["candidate_415"]["build_attempts"] == 1 and
            state["candidate_415"]["ota_attempts"] == 1,
            "Consumed .415 Build1/OTA1 changed")
    return manifest, shadow.shadow_candidate(state, manifest)


def output_history(accepted_state, timestamp):
    """Model CURRENT and append-only action history using existing commit."""
    path = ROOT / ".work-state/CURRENT"
    old_lines = path.read_text().splitlines()
    commits = [item.split("=", 1)[1] for item in old_lines
               if item.startswith("commit=")]
    require(len(commits) == 1, "Checkpoint commit is missing or ambiguous")
    commit = commits[0]
    stage = accepted_state["current_stage"]
    status = accepted_state["current_task_status"]
    message = accepted_state["current_task"]
    require(all("\n" not in value and "\r" not in value
                for value in (stage, status, message)), "Multiline checkpoint")
    current = (
        f"timestamp={timestamp}\nstage={stage}\nstatus={status}\n"
        f"commit={commit}\nmessage={message}\n"
    ).encode()
    old_actions = (ROOT / ".work-state/actions.log").read_bytes()
    require(old_actions.endswith(b"\n"), "Action log has no final newline")
    action = f"{timestamp} | {status} | {stage} | commit={commit} | {message}\n"
    return current, old_actions + action.encode()


def approved_receipt(signed, timestamp):
    """Bind a new accepted receipt to the immutable original signed draft."""
    return {
        "schema": "usp-hardware-accepted-v2-ed25519-v1",
        "version": "0.115.415-dev",
        "status": "HARDWARE_ACCEPTED_V2",
        "accepted_at": timestamp,
        "reviewer_id": signed["reviewer_id"],
        "source_receipt_sha256": signed["receipt_sha256"],
        "signed_approval_sha256": signed["approval_sha256"],
        "original_evidence_files": 24,
    }


def owner_record(state, timestamp):
    """Preserve unrelated owner fields while mirroring accepted pointers."""
    owner = json.loads((ROOT / ".work-state/OWNER.json").read_text())
    require(not owner.get("active_jobs"), "Cannot accept with active owner jobs")
    owner["accepted_rollback"] = "0.115.415-dev"
    owner["physical"] = "0.115.415-dev"
    owner["source"] = "0.115.415-dev"
    owner["current_stage"] = state["current_stage"]
    owner["stage"] = state["current_stage"]
    owner["note"] = state["current_task"]
    owner["recorded_at"] = timestamp
    return owner


def build_signed_payload(authority, approval):
    """Model six final release files using verified signing and evidence."""
    signed = signed_source(authority, approval)
    engine = load("usp_payload_engine", ROOT / "scripts/receipt_v2_atomic.py")
    try:
        engine.fixture_guard(ROOT)
    except ValueError:
        pass
    else:
        raise ValueError("Production writes must remain disabled")
    manifest, state = manifest_and_state()
    timestamp = datetime.now(timezone.utc).isoformat()
    state["updated_at"] = timestamp
    current, actions = output_history(state, timestamp)
    contents = (encoded(approved_receipt(signed, timestamp)),
                encoded(manifest), encoded(state), current,
                encoded(owner_record(state, timestamp)), actions)
    require(len(engine.TARGETS) == len(contents) == 6,
            "The acceptance payload must contain six files")
    require(state["accepted_version"] == manifest["version"] ==
            "0.115.415-dev", "Accepted version does not match manifest")
    return signed, dict(zip(engine.TARGETS, contents))


def preview(authority=AUTHORITY, approval=APPROVAL):
    """Hash hypothetical accepted content; never write it to the project."""
    signed, proposed = build_signed_payload(authority, approval)
    return {
        "status": "SIGNED_SIX_FILE_PAYLOAD_PREVIEW_NOT_APPLIED",
        "release": "0.115.415-dev",
        "accepted_currently": "0.115.414-dev",
        "source_receipt_sha256": signed["receipt_sha256"],
        "proposed_sha256": {
            key: sha256(value).hexdigest()
            for key, value in proposed.items()
        },
        "files_generated_in_memory": len(proposed),
        "production_files_written": 0,
        "release_accepted": False,
        "firmware_image_built": False,
        "device_actions_called": False,
    }


def main():
    """Show the signed payload contract, never run an acceptance apply."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Exclusive JSON preview")
    args = parser.parse_args()
    try:
        result = preview()
    except (ValueError, OSError, KeyError, TypeError) as error:
        logger.error("RECEIPT_V2_PAYLOAD=BLOCKED {}", error)
        raise SystemExit(2) from error
    if args.output:
        with args.output.open("x") as stream:
            stream.write(encoded(result).decode())
    logger.info("RECEIPT_V2_PAYLOAD=PREVIEW_ONLY files={} written=0",
                result["files_generated_in_memory"])


if __name__ == "__main__":
    main()

