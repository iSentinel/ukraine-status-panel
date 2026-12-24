#!/usr/bin/env python3
"""Verify preview runner checks disk space before a single compiler call."""

import argparse
import json
from pathlib import Path
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/compile-preview-safe.sh"
CONFIG = ROOT / ("firmware/ukraine-status-panel-outage-"
                 "date-safe-preview-0.115.453-dev.yaml")


def guard_contract() -> None:
    """Require exact toolchain, lock, disk threshold and no implicit OTA."""
    text = SCRIPT.read_text()
    required = (
        'ESPHOME_BIN="/opt/esphome-2026.11.0/bin/esphome"',
        'LOCK="$ROOT/.work-state/production-build.lock"',
        '"$PYTHON_BIN" "$HEADROOM" --path "$ROOT" --min-gib 6',
        "flock -n 9",
        "--check-only",
        '"$ESPHOME_BIN" compile "$CONFIG"',
    )
    if any(token not in text for token in required):
        raise ValueError("Safe preview build contract was changed")
    start = text.index("exec 9>")
    if text.index('"$PYTHON_BIN" "$HEADROOM" --path "$ROOT" --min-gib 6',
                  start) > text.index('"$ESPHOME_BIN" compile "$CONFIG"'):
        raise ValueError("Disk preflight must precede the compiler")
    if "esphome upload" in text or "esphome run" in text:
        raise ValueError("Preview wrapper unexpectedly permits OTA")


def command(*args) -> subprocess.CompletedProcess:
    """Run only --help or --check-only, never start a compiler."""
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True,
        text=True, timeout=25,
    )


def main() -> None:
    """Exercise safe dry-run paths without connecting to hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    guard_contract()
    help_result = command("--help")
    if help_result.returncode or "--check-only" not in help_result.stdout:
        raise ValueError("Preview wrapper help unavailable")
    missing = command("--check-only")
    if missing.returncode != 2:
        raise ValueError("Preview runner accepted missing config")
    inspected = command("--config", str(CONFIG), "--check-only")
    if inspected.returncode not in (0, 3):
        raise ValueError("Preview headroom check returned an unknown status")
    report = json.loads((ROOT / "artifacts/review433-outage-date453-20261119/"
                         "frozen-453/build-evidence.json").read_text())
    if report["ota_attempts"] != 0 or report["release_go"]:
        raise ValueError("Current release pin unexpectedly promoted")
    logger.info("PREVIEW_BUILD_WRAPPER=PASS "
                "headroom_check_exit={} ota=0 no_compiler=1",
                inspected.returncode)


if __name__ == "__main__":
    main()
