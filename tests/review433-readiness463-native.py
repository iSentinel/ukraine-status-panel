#!/usr/bin/env python3
"""Validate .463 source readiness without inventing a binary or approval."""

import argparse
from copy import deepcopy
from pathlib import Path
import sys

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from review433_readiness463 import (
    BASE, INTENT, MANIFEST, OTA_SHA, collect_463, validate, validate_build,
    PATH_AUDIT, validate_path_audit,
)
from review433_readiness459 import read_json


def negative_cases(receipt, owner):
    """Reject fabricated version, build, release and approval claims."""
    cases = [
        ("receipt", "candidate", "0.115.461-dev"),
        ("receipt", "source_sha256", "0" * 64),
        ("receipt", "generated_main_sha256", "0" * 64),
        ("receipt", "checks", {}),
        ("receipt", "production_builds", 1),
        ("receipt", "ota_attempts", 1),
        ("receipt", "release_go", True),
        ("receipt", "physical_visual_tested", True),
        ("owner", "source_candidate", "0.115.461-dev"),
        ("owner", "owner_confirmed_exact_ota_hash", True),
        ("owner", "formal_owner_record_written", True),
        ("owner", "release_approval", True),
        ("owner", "ota_authorized", True),
    ]
    for target, key, value in cases:
        r, o = deepcopy(receipt), deepcopy(owner)
        (r if target == "receipt" else o)[key] = value
        try:
            validate(r, o)
        except ValueError:
            continue
        raise AssertionError(f"Unsafe mutation accepted: {target}.{key}")
    return len(cases)


def build_negative_cases(build):
    """Reject fabricated compiled-image and reproducibility evidence."""
    cases = [
        ("candidate", "0.115.461-dev"),
        ("compiled_generated_main_sha256", "0" * 64),
        ("prebuild_generated_main_sha256", "0" * 64),
        ("generated_main_matches_prebuild", True),
        ("independent_binary_reproducibility", True),
        ("exact_owner_approval", True),
        ("full_regression", True),
        ("release_go", True),
        ("ota_attempts", 1),
        ("device_writes", 1),
        ("images", {}),
    ]
    for key, value in cases:
        modified = deepcopy(build)
        modified[key] = value
        try:
            validate_build(modified)
        except ValueError:
            continue
        raise AssertionError(f"Unsafe build mutation accepted: {key}")
    return len(cases)


def main():
    """Exercise real pinned evidence and independent negative mutations."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    report = collect_463(ROOT)
    assert report["release_go"] is False
    assert report["software"]["candidate_ota_sha256"] == OTA_SHA
    assert "GENERATED_MAIN_EPOCH_MISMATCH" not in report["blockers"]
    assert report["software"]["generated_main_path_difference_explained"]
    assert report["software"]["independent_binary_reproducibility"] is False
    assert "FULL_463_BUILD" not in report["blockers"]
    assert "EXACT_IMAGE_OWNER_APPROVAL" in report["blockers"]
    receipt, _ = read_json(ROOT, BASE / "receipt-final.json")
    owner, _ = read_json(ROOT, INTENT)
    count = negative_cases(receipt, owner)
    build, _ = read_json(ROOT, MANIFEST)
    count += build_negative_cases(build)
    audit, _ = read_json(ROOT, PATH_AUDIT)
    for key, value in (("non_path_differences", 1),
                       ("historical_original_file_recovered", True),
                       ("binary_reproducibility", True),
                       ("historical_sha256", "0" * 64)):
        changed = deepcopy(audit)
        changed[key] = value
        try:
            validate_path_audit(changed)
        except ValueError:
            count += 1
            continue
        raise AssertionError(f"Unsafe path audit mutation: {key}")
    logger.info("READINESS463=PASS negative_cases={} release=NO_GO", count)


if __name__ == "__main__":
    main()
