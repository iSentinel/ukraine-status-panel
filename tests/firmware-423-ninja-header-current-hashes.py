#!/usr/bin/env python3
"""Pin current nonsensitive QR423 Ninja headers, never claim build-era seal."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILD = (ROOT / "firmware/.esphome/.esphome/build/"
         "usp-qr-webui-preview-0-115-423/build")
NINJA = "/root/.cache/esphome/idf/tools/ninja/1.12.1/ninja"
INDEX_HASH = "d2305e2b56f032b2b8f94a81b7f5c07f62425d9e045f8369edad8f4973bbe082"
PRIVATE_NAME = re.compile(
    r"(?:secret|password|credential|private[-_]key|api[-_]key|token)",
    flags=re.IGNORECASE)


def file_hash(path):
    """Hash a non-symlink regular file and reject concurrent mutation."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing or symlinked dependency")
    before = path.stat()
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError("Header changed during hashing")
    return {"sha256": digest.hexdigest(), "bytes": before.st_size,
            "mtime_ns": before.st_mtime_ns}


def header_paths():
    """Parse existing Ninja index through a read-only query."""
    index = BUILD / ".ninja_deps"
    if file_hash(index)["sha256"] != INDEX_HASH:
        raise ValueError("Preserved Ninja index SHA256 mismatch")
    result = subprocess.run(
        [NINJA, "-C", str(BUILD), "-t", "deps"],
        capture_output=True, text=True, timeout=45, check=True)
    return sorted({line.strip() for line in result.stdout.splitlines()
                   if line.startswith("    ") and line.strip()})


def secure_path(name):
    """Resolve dependency paths only inside the expected build environment."""
    path = Path(name)
    if not path.is_absolute():
        path = BUILD / path
    allowed = (ROOT, Path("/root/.cache/esphome/idf"))
    if (not path.is_file() or path.is_symlink()
            or not any(path.resolve().is_relative_to(x) for x in allowed)):
        raise ValueError("Unexpected or unsafe Ninja header")
    return path


def inventory():
    """Hash current nonsensitive dependencies; exclude private-name paths."""
    names = header_paths()
    if len(names) != 4277:
        raise ValueError("Unexpected Ninja header graph size")
    skipped = []
    recorded = []
    for name in names:
        path = secure_path(name)
        if PRIVATE_NAME.search(name):
            skipped.append(name)
            continue
        info = file_hash(path)
        recorded.append({"path": name, **info})
    if len(skipped) != 20 or len(recorded) != 4257:
        raise ValueError("Unexpected privacy exclusion count")
    return {"status": "NINJA_HEADERS_CURRENT_SHA_SNAPSHOT_UNSEALED",
            "firmware": "0.115.423-dev",
            "ninja_deps_sha256": INDEX_HASH,
            "paths_in_original_index": 4277,
            "current_header_files_hashed": len(recorded),
            "sensitive_name_paths_not_hashed": len(skipped),
            "sensitive_name_paths_saved": False,
            "header_rows": recorded,
            "original_compile_epoch_sealed": False,
            "historical_content_proven": False,
            "reproducible_build_proven": False,
            "formal_release_approved": False,
            "no_secret_file_contents_or_hashes_saved": True,
            "device_contacted": False, "builds": 0,
            "ota_attempts": 0, "uart_openings": 0}


def validate_gates(report):
    """Never allow present-day header hashes to become release proofs."""
    required = {
        "status": "NINJA_HEADERS_CURRENT_SHA_SNAPSHOT_UNSEALED",
        "firmware": "0.115.423-dev",
        "ninja_deps_sha256": INDEX_HASH,
        "paths_in_original_index": 4277,
        "current_header_files_hashed": 4257,
        "sensitive_name_paths_not_hashed": 20,
        "sensitive_name_paths_saved": False,
        "original_compile_epoch_sealed": False,
        "historical_content_proven": False,
        "reproducible_build_proven": False,
        "formal_release_approved": False,
        "no_secret_file_contents_or_hashes_saved": True,
        "device_contacted": False, "builds": 0,
        "ota_attempts": 0, "uart_openings": 0,
    }
    if any(report.get(key) != value for key, value in required.items()):
        raise ValueError("Unsafe or outdated Ninja header snapshot metadata")


def validate_rows(report):
    """Verify every nonsensitive file against current disk bytes."""
    names = header_paths()
    expected = {name for name in names if not PRIVATE_NAME.search(name)}
    rows = report.get("header_rows")
    if not isinstance(rows, list) or len(rows) != 4257:
        raise ValueError("Missing current header SHA rows")
    seen = set()
    for row in rows:
        name = row.get("path")
        if (not isinstance(name, str) or name not in expected
                or name in seen or PRIVATE_NAME.search(name)):
            raise ValueError("Missing, duplicate or private header path")
        seen.add(name)
        current = file_hash(secure_path(name))
        if (row.get("sha256") != current["sha256"]
                or row.get("bytes") != current["bytes"]
                or row.get("mtime_ns") != current["mtime_ns"]):
            raise ValueError("Current header content or metadata changed")
    if seen != expected:
        raise ValueError("Not every saved Ninja header was inventoried")
    return len(seen)


def main():
    """Write one exclusive private report or display --help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = inventory()
    fd = os.open(args.output, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    logger.info("QR423_NINJA_HEADER_HASHES=PASS hashed={} privacy_excluded={}",
                report["current_header_files_hashed"],
                report["sensitive_name_paths_not_hashed"])


if __name__ == "__main__":
    main()
