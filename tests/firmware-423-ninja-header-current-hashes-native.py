#!/usr/bin/env python3
"""Reject forged or privacy-unsafe QR423 current Ninja header snapshots."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/firmware-423-ninja-header-current-hashes.py"
REPORT = (ROOT / "artifacts/0.115.423-dev-qr-preview-20261113-0312/"
          "qr423-current-ninja-headers-privacy-unsealed.json")


def load_module():
    """Import read-only snapshot checks without invoking its CLI."""
    spec = importlib.util.spec_from_file_location("usp423ninjasha", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(call):
    """Raise if corrupted or elevated provenance is accepted."""
    try:
        call()
    except (ValueError, KeyError, TypeError, OSError):
        return 1
    raise AssertionError("Forged SHA256 header evidence passed validation")


def gate_cases(module, report):
    """Test false source-era, build, release and privacy assertions."""
    changes = (
        ("status", "SEALED_HISTORICAL_SOURCES"),
        ("firmware", "0.115.422-dev"),
        ("ninja_deps_sha256", "0" * 64),
        ("paths_in_original_index", 999),
        ("current_header_files_hashed", 4277),
        ("sensitive_name_paths_not_hashed", 0),
        ("sensitive_name_paths_saved", True),
        ("original_compile_epoch_sealed", True),
        ("historical_content_proven", True),
        ("reproducible_build_proven", True),
        ("formal_release_approved", True),
        ("no_secret_file_contents_or_hashes_saved", False),
        ("device_contacted", True),
        ("builds", 1),
        ("ota_attempts", 1),
        ("uart_openings", 1),
    )
    count = 0
    for key, value in changes:
        forged = dict(report)
        forged[key] = value
        count += reject(lambda: module.validate_gates(forged))
    return count


def row_cases(module, report):
    """Require exact local paths, digests, metadata and no duplicate."""
    changes = (
        ("sha256", "f" * 64),
        ("bytes", -1),
        ("mtime_ns", 0),
        ("path", "/tmp/wrong/header.h"),
        ("path", "/root/project/secret_token.h"),
    )
    count = 0
    for key, value in changes:
        changed = deepcopy(report)
        changed["header_rows"][0][key] = value
        count += reject(lambda: module.validate_rows(changed))
    short = dict(report)
    short["header_rows"] = report["header_rows"][:-1]
    return count + reject(lambda: module.validate_rows(short))


def link_case(module):
    """Never read symlink-backed private headers as untrusted sources."""
    with TemporaryDirectory(prefix="qr423-ninja-sha-") as temp:
        target = Path(temp) / "header.h"
        target.write_text("int x;")
        alias = Path(temp) / "alias.h"
        alias.symlink_to(target)
        return reject(lambda: module.file_hash(alias))


def main():
    """Run native fail-closed QA, supporting -h and --help."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_module()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    module.validate_gates(report)
    assert module.validate_rows(report) == 4257
    count = 1 + gate_cases(module, report)
    count += row_cases(module, report)
    count += link_case(module)
    logger.info("QR423_NINJA_SHA_NATIVE=PASS cases={} hashed=4257 "
                "sensitive_exclusions=20 historical_seal=False", count)


if __name__ == "__main__":
    main()
