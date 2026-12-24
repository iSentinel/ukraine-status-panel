#!/usr/bin/env python3
"""Refuse mixed-firmware LCD evidence before any owner visual acceptance."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "artifacts/0.115.420-dev-r8-shelly-connection-20261106"
FILES = {
    "baseline": ROOT / ("artifacts/review433-dma-investigation-20261118/"
                        "441-coverage-revalidated/baseline-441.json"),
    "analysis": OLD / "lcd-flicker-offline-baseline-analysis-20261106-2224.json",
    "uart": OLD / "lcd-uart-analysis-412-baseline-20261106.json",
}
EXPECTED = "0.115.441-dev"


def digest(path: Path) -> str:
    """Hash exact JSON input without altering the source."""
    return sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> dict:
    """Refuse symlinked, excessive or non-object supporting evidence."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError("Missing or unsafe evidence source")
    document = json.loads(path.read_text())
    if type(document) is not dict:
        raise ValueError("LCD evidence root is not an object")
    return document


def epoch_gaps(version: str, records: dict) -> list:
    """Require the same *explicit* physical version for each source."""
    if not version:
        raise ValueError("Expected hardware version was not supplied")
    names = {
        "baseline": "physical_panel_version",
        "analysis": "version",
        "uart": "firmware_version",
        "frame": "firmware_version",
        "human": "observed_firmware_version",
    }
    problems = []
    for name, key in names.items():
        record = records.get(name)
        if record is None:
            problems.append(f"{name}_evidence_absent")
        elif record.get(key) != version:
            problems.append(f"{name}_firmware_epoch_not_verified")
    return problems


def assess(version: str, records: dict) -> dict:
    """Block release even for matching versions without complete physical QA."""
    gaps = epoch_gaps(version, records)
    return {
        "status": ("NO_GO_MIXED_OR_MISSING_EPOCH"
                   if gaps else "EPOCHS_MATCH_PHYSICAL_REVIEW_STILL_REQUIRED"),
        "expected_physical_version": version,
        "recorded_versions": {
            "baseline": (records.get("baseline") or {}).get("physical_panel_version"),
            "analysis": (records.get("analysis") or {}).get("version"),
            "uart": (records.get("uart") or {}).get("firmware_version"),
            "frame": (records.get("frame") or {}).get("firmware_version"),
            "human": (records.get("human") or {}).get("observed_firmware_version"),
        },
        "epoch_gaps": gaps,
        "physical_visual_acceptance": False,
        "physical_frame_trace_verified": False,
        "device_contacted": False,
        "ota_attempts": 0,
        "release_go": False,
    }


def main() -> None:
    """Produce a new exclusive report from offline, immutable inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=EXPECTED)
    parser.add_argument("--baseline", type=Path, default=FILES["baseline"])
    parser.add_argument("--analysis", type=Path, default=FILES["analysis"])
    parser.add_argument("--uart", type=Path, default=FILES["uart"])
    parser.add_argument("--frame", type=Path)
    parser.add_argument("--human", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    paths = {key: getattr(args, key) for key in
             ("baseline", "analysis", "uart", "frame", "human")}
    records = {key: load(path) if path else None
               for key, path in paths.items()}
    result = assess(args.version, records)
    result["timestamp"] = datetime.now().astimezone().isoformat()
    result["input_sha256"] = {key: digest(path) for key, path in paths.items()
                              if path is not None}
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new and its parent must exist")
    with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT |
                          os.O_EXCL, 0o600), "w") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write("\n")
    logger.info("LCD_EPOCH_GATE={} mismatches={} release=NO_GO",
                result["status"], len(result["epoch_gaps"]))


if __name__ == "__main__":
    main()
