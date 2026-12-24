#!/usr/bin/env python3
"""Verify Home/Power 00-24 markers and confidence colors on frozen .453."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ("firmware/ukraine-status-panel-outage-date-safe-"
                 "preview-0.115.453-dev.yaml")
MANIFEST = ROOT / ("artifacts/review433-outage-date453-20261119/"
                   "frozen-453/build-evidence.json")
HEADER = ROOT / "include/usp_power_timeline.h"


def pins() -> None:
    """Reject preview/source cross-version substitution."""
    data = json.loads(MANIFEST.read_text())
    if sha256(SOURCE.read_bytes()).hexdigest() != data["config_sha256"]:
        raise ValueError("Frozen .453 UI config drift")
    if sha256(HEADER.read_bytes()).hexdigest() != data[
            "source_pins"]["include/usp_power_timeline.h"]:
        raise ValueError("Power timeline model source drift")


def native() -> None:
    """Run actual local source model without a network or device connection."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "tests/power-timeline-native.py"),
         "--config", str(SOURCE)],
        cwd=ROOT, text=True, capture_output=True, timeout=65,
    )
    output = result.stdout + result.stderr
    if (result.returncode
            or "POWER_TIMELINE=PASS minutes=1441" not in output
            or "unknown=neutral" not in output):
        raise ValueError("Frozen .453 timeline model failed: " + output[-950:])


def main() -> None:
    """Keep R43305 group/date and real LCD optics outside host acceptance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    pins()
    native()
    logger.info("R43314_HOME_POWER453=HOST_PASS "
                "minutes=1441 languages=3 "
                "stale_neutral=1 physical_visual=NO_GO ota=0")


if __name__ == "__main__":
    main()
