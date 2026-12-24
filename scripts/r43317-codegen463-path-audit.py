#!/usr/bin/env python3
"""Verify .463 codegen differences are limited to known #line paths."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
BASE = Path("artifacts/review433-visible-outage463-20261122")
FROZEN = BASE / "frozen-463/generated-main.private.cpp"
YAML = b"firmware/ukraine-status-panel-visible-outage-preview-0.115.463-dev.yaml"
TREE = b".esphome/build/usp-visible-outage-preview-0-115-463/src/main.cpp"
COMPILED = "508abd3b9c4ae2d2fcff5c6d436be9f62c5c15c0214a90b697af74a728aa2b9d"
HISTORICAL = "57d50c852689638c651c1946f7167ac57938395bd7a3e58493563b75e0ce8de4"
PATTERN = re.compile(
    rb'^([ \t]*#line[ \t]+\d+[ \t]+")([^"\r\n]+)("[ \t]*)$',
    re.M,
)


def digest(payload):
    """Hash exact bytes without altering the evidence file."""
    return sha256(payload).hexdigest()


def change_paths(payload, mapping):
    """Replace only complete recognized #line filename fields."""
    counts = {path: 0 for path in mapping}

    def replace(match):
        path = match[2]
        if path not in mapping:
            raise ValueError("Unexpected #line filename")
        counts[path] += 1
        return match[1] + mapping[path] + match[3]

    result = PATTERN.sub(replace, payload)
    if sorted(counts.values()) != [1097, 2053]:
        raise ValueError("Unexpected directive counts")
    return result, counts


def canonical(payload, root, scratch=None):
    """Retain every byte except the two exact permitted filename fields."""
    prefix = str(root).encode() + b"/"
    yaml_path = prefix + YAML if scratch is None else YAML
    main_path = (prefix + b"firmware/.esphome/" + TREE
                 if scratch is None else str(scratch).encode() + b"/" + TREE)
    return change_paths(payload, {
        yaml_path: YAML,
        main_path: b"main.cpp",
    })[0]


def historical_from_compiled(payload, root):
    """Reconstruct the old byte stream, not its original file provenance."""
    prefix = str(root).encode() + b"/"
    main = prefix + b"firmware/.esphome/" + TREE
    reconstructed, counts = change_paths(payload, {
        prefix + YAML: YAML,
        main: main,
    })
    if digest(reconstructed) != HISTORICAL:
        raise ValueError("Historical SHA cannot be reproduced")
    return counts[prefix + YAML]


def inspect(root, evidence):
    """Compare independent seeds and the exact archived compiled source."""
    compiled = (root / FROZEN).read_bytes()
    if digest(compiled) != COMPILED:
        raise ValueError("Frozen compiled main changed")
    scratch = Path((evidence / "scratch-path.txt").read_text().strip())
    if scratch.parent != Path("/tmp") or not scratch.name.startswith("usp-463-repro-"):
        raise ValueError("Unexpected isolated directory")
    canonical_compiled = canonical(compiled, root)
    outputs = {}
    for seed in ("10001", "99991"):
        path = evidence / f"main-{seed}.private.cpp"
        raw = path.read_bytes()
        if canonical(raw, root, scratch / f"seed-{seed}") != canonical_compiled:
            raise ValueError(f"Non-path source difference for seed {seed}")
        outputs[seed] = digest(raw)
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "EXACT_HISTORICAL_SHA_RECONSTRUCTED_PATH_ONLY",
        "candidate": "0.115.463-dev", "compiled_sha256": COMPILED,
        "historical_sha256": HISTORICAL, "seed_sha256": outputs,
        "canonical_sha256": digest(canonical_compiled),
        "historical_yaml_path_replacements": historical_from_compiled(
            compiled, root),
        "historical_bytes_reconstructed": True,
        "historical_original_file_recovered": False,
        "non_path_differences": 0, "binary_reproducibility": False,
        "release_go": False, "ota_attempts": 0,
    }


def main():
    """Write a new receipt and report the narrowly scoped result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = inspect(ROOT, args.evidence)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    logger.info("CODEGEN463_PATH_AUDIT=PASS seed_count=2 historical_sha=PASS "
                "binary_reproducibility=NOT_TESTED ota=0")


if __name__ == "__main__":
    main()
