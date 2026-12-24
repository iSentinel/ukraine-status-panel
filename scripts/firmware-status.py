#!/usr/bin/env python3
"""Show the observed panel, active candidate and accepted rollback separately."""

import argparse
import hashlib
import json
from pathlib import Path
import re

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("physical", "candidate", "rollback")


def checked_file(root, relative, expected):
    """Load a pinned evidence file under the checkout."""
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Evidence is missing or outside the checkout")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Evidence digest mismatch: {relative}")
    return data


def read_record(root, inventory, role):
    """Require a version, date and evidence for every firmware role."""
    record = inventory[role]
    if not re.fullmatch(r"\d+\.\d+\.\d+-dev", record["version"]):
        raise ValueError(f"Invalid {role} version")
    if not record["recorded_at"] or not record["status"]:
        raise ValueError(f"Incomplete {role} record")
    evidence = json.loads(checked_file(
        root, record["evidence"], record["evidence_sha256"]
    ))
    if evidence.get("version") != record["version"]:
        raise ValueError(f"Evidence version mismatch: {role}")
    digest = record["ota_sha256"]
    if digest is None:
        if role != "candidate" or record["status"] != "SOURCE_QUALIFIED":
            raise ValueError(f"Missing {role} image digest")
    elif not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError(f"Invalid {role} image digest")
    return record


def read_status(root):
    """Distinguish independently tracked version roles and verify aliases."""
    root = root.resolve()
    path = root / ".work-state/firmware-progress.json"
    state = json.loads(path.read_text())
    inventory = state["firmware_inventory"]
    if inventory["schema"] != 1:
        raise ValueError("Unsupported firmware inventory schema")
    roles = {role: read_record(root, inventory, role) for role in ROLES}
    if roles["physical"]["version"] != state["physical_device_version_actual"]:
        raise ValueError("Physical evidence and checkpoint disagree")
    if roles["rollback"]["version"] != state["accepted_version"]:
        raise ValueError("Rollback evidence and accepted checkpoint disagree")
    if roles["rollback"]["ota_sha256"] != state["accepted_ota_sha256"]:
        raise ValueError("Rollback image and accepted checkpoint disagree")
    return {"stage": state["current_stage"], **roles}


def main():
    """Print the verified inventory for humans or scripts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        print(json.dumps(read_status(args.root), ensure_ascii=False, indent=2))
    except (KeyError, ValueError, OSError, TypeError) as exc:
        logger.error("Cannot read firmware inventory: {}", exc)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
