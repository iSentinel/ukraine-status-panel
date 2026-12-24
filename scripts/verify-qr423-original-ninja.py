#!/usr/bin/env python3
"""Check an independently recovered QR423 Ninja index against its original SHA."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ORIGINAL_PIN = (
    "d2305e2b56f032b2b8f94a81b7f5c07f62425d9e045f8369edad8f4973bbe082"
)


def digest(path: Path) -> str:
    """Hash a read-only regular file without loading it all into memory."""
    result = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def evaluate(path: Path) -> dict:
    """Never accept generated or missing files as original QR423 proof."""
    present = path.is_file() and not path.is_symlink()
    actual = digest(path) if present else None
    exact = actual == ORIGINAL_PIN if present else False
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "ORIGINAL_INDEX_HASH_MATCH_ONLY" if exact else
                  ("NINJA_INDEX_HASH_MISMATCH" if present else
                   "NINJA_INDEX_MISSING_OR_UNSAFE"),
        "candidate": str(path),
        "original_sha256": ORIGINAL_PIN,
        "candidate_sha256": actual,
        "candidate_bytes": path.stat().st_size if present else None,
        "original_index_hash_match": exact,
        "original_cpp_and_compiler_graph_verified": False,
        "formal_release_accepted": False,
        "full_qr423_acceptance": False,
        "device_writes": 0,
        "firmware_builds": 0,
        "ota_attempts": 0,
        "release_go": False,
    }


def arguments() -> argparse.Namespace:
    """Require an explicit file, never infer candidate from a build tree."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    options = parser.parse_args()
    if options.output is not None and (
            options.output.exists() or not options.output.parent.is_dir()):
        parser.error("Output must be new in an existing directory")
    return options


def main() -> None:
    """Return 3 on missing/wrong hash and never modify the input index."""
    options = arguments()
    report = evaluate(options.candidate)
    if options.output is not None:
        with os.fdopen(os.open(options.output, os.O_CREAT | os.O_EXCL |
                              os.O_WRONLY, 0o600), "w") as result:
            json.dump(report, result, ensure_ascii=False, indent=2)
            result.write("\n")
    logger.info("QR423_ORIGINAL_INDEX={} exact_sha={} release=NO_GO",
                report["status"], report["original_index_hash_match"])
    if not report["original_index_hash_match"]:
        raise SystemExit(3)


if __name__ == "__main__":
    main()
