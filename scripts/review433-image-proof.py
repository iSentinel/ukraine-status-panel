#!/usr/bin/env python3
"""Bind a frozen image to explicit release evidence; never attest device flash."""

import argparse
import hashlib
import json
from pathlib import Path
import re

from loguru import logger

ROLES = {"ota": "firmware.ota.bin", "factory": "firmware.factory.bin"}


def sha256(path):
    """Hash a regular file without trusting a filename or following symlinks."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Image or evidence file missing or is a symlink")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    """Reject malformed or non-object JSON before trusting its fields."""
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise ValueError("Malformed release or identity evidence") from exc
    if not isinstance(value, dict):
        raise ValueError("Evidence JSON must be an object")
    return value


def sha_field(value):
    """Check an exact lowercase SHA256 digest, not merely a hex-looking prefix."""
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("Invalid SHA256 evidence format")
    return value


def image_fields(evidence, role):
    """Select only one role-specific file from the frozen build evidence."""
    if role not in ROLES:
        raise ValueError("Unknown firmware role")
    images = evidence.get("images")
    if not isinstance(images, dict):
        raise ValueError("Build images inventory missing")
    record = images.get(ROLES[role])
    if not isinstance(record, dict) or isinstance(record.get("bytes"), bool):
        raise ValueError("Build image role missing or corrupt")
    if not isinstance(record["bytes"], int) or record["bytes"] <= 0:
        raise ValueError("Image byte count invalid")
    return record


def inspect(evidence_path, role, version, claimed_sha, pinned_evidence_sha,
            identity_path=None):
    """Prove local image bytes, never infer installed flash bytes from version."""
    sha_field(claimed_sha)
    if sha256(evidence_path) != sha_field(pinned_evidence_sha):
        raise ValueError("Build evidence SHA256 does not match frozen anchor")
    evidence = read_json(evidence_path)
    if evidence.get("version") != version:
        raise ValueError("Wrong build version")
    record = image_fields(evidence, role)
    expected = sha_field(record["sha256"])
    file = evidence_path.parent / ROLES[role]
    if not file.is_file() or file.is_symlink():
        raise ValueError("Frozen image not a regular file")
    if file.stat().st_size != record["bytes"]:
        raise ValueError("Image size mismatches evidence")
    if sha256(file) != expected or expected != claimed_sha:
        raise ValueError("Image SHA256 mismatches evidence or release claim")
    identity_version = None
    if identity_path is not None:
        identity = read_json(identity_path)
        if identity.get("name") != "ukraine-status-panel" or \
                identity.get("version") != version or \
                not isinstance(identity.get("build"), str) or \
                not identity["build"].strip():
            raise ValueError("Saved device identity does not match version")
        identity_version = identity["version"]
    return {
        "status": "PASS_BUILD_IMAGE_ONLY", "version": version, "role": role,
        "image_sha256": expected, "evidence_sha256": pinned_evidence_sha,
        "saved_device_version": identity_version,
        "saved_identity_is_new_live_contact": False,
        "installed_flash_sha256_measured": False,
        "release_go": False, "ota_attempts": 0,
    }


def main():
    """Check one named image role and optionally write an exclusive proof."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--role", choices=tuple(ROLES), required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--claimed-sha256", required=True)
    parser.add_argument("--evidence-sha256", required=True)
    parser.add_argument("--saved-identity", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    proof = inspect(args.evidence, args.role, args.version, args.claimed_sha256,
                    args.evidence_sha256, args.saved_identity)
    if args.output:
        with args.output.open("x") as stream:
            json.dump(proof, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    logger.info("R433_IMAGE_PROOF={} role={} flash_measured=False",
                proof["status"], args.role)


if __name__ == "__main__":
    main()
