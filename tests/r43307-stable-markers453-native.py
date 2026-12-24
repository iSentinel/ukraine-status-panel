#!/usr/bin/env python3
"""Verify stable marker cache on exact .453 without any physical UI actions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ("firmware/ukraine-status-panel-outage-date-safe-"
                 "preview-0.115.453-dev.yaml")
HEADER = ROOT / "include/usp_stable_threat_markers.h"
MANIFEST = ROOT / ("artifacts/review433-outage-date453-20261119/"
                   "frozen-453/build-evidence.json")


def check_source() -> None:
    """Require the frozen exact header and candidate YAML SHA pins."""
    data = json.loads(MANIFEST.read_text())
    if sha256(HEADER.read_bytes()).hexdigest() != data[
            "source_pins"]["include/usp_stable_threat_markers.h"]:
        raise ValueError("Frozen .453 marker cache header changed")
    if sha256(CONFIG.read_bytes()).hexdigest() != data["config_sha256"]:
        raise ValueError("Frozen .453 marker consumer YAML changed")


def execute() -> None:
    """Use existing ASan/UBSan fixture with this exact candidate version."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "tests/stable-markers-native.py"),
         "--source", str(CONFIG), "--header", str(HEADER)],
        cwd=ROOT, capture_output=True, text=True, timeout=90,
    )
    text = result.stdout + result.stderr
    if (result.returncode or "R43307_STABLE_MARKERS=PASS" not in text
            or "R43307_STAGED_LVGL=PASS" not in text):
        raise ValueError("Frozen marker fixture failed: " + text[-950:])


def main() -> None:
    """Check source-side cache only, leave visual acceptance open."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_source()
    execute()
    logger.info("R43307_MARKERS453=SOURCE_HOST_PASS "
                "reorder=1 no_redraw=1 heading_wrap=1 "
                "hardware_visual=NO_GO ota=0")


if __name__ == "__main__":
    main()
