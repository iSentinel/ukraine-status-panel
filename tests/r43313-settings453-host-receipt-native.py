#!/usr/bin/env python3
"""Verify saved .453 LVGL 9.6 Settings pointer QA against its source SHA."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/review433-settings453-20261119"
HOST = BASE / "host-lvgl96"
FROZEN = ROOT / ("artifacts/review433-outage-date453-20261119/"
                 "frozen-453/build-evidence.json")
SOURCE = ROOT / ("firmware/ukraine-status-panel-outage-date-"
                 "safe-preview-0.115.453-dev.yaml")


def source() -> None:
    """Reject a forged host test for a different firmware YAML."""
    data = json.loads(FROZEN.read_text())
    if sha256(SOURCE.read_bytes()).hexdigest() != data["config_sha256"]:
        raise ValueError("Frozen .453 Settings source differs")


def host() -> None:
    """Require the exact saved real-LVGL pointer and section results."""
    expected = (
        "SETTINGS_TOUCH_LVGL=PASS controls=20",
        "tap_cases=200", "outside_cases=40",
        "button_drags_cancel=20", "background_swipes=20",
        "physical_touch=not_tested",
    )
    text = (HOST / "result.log").read_text()
    if any(fragment not in text for fragment in expected):
        raise ValueError("Incomplete .453 Settings LVGL pointer evidence")
    sections = (HOST / "sections-result.log").read_text()
    if any(fragment not in sections for fragment in (
            "SETTINGS_SECTIONS_LVGL=PASS",
            "selections256", "exclusive6", "hidden_clicks0")):
        raise ValueError("Missing six-section LVGL event evidence")


def layout() -> None:
    """Check 48px minimum while retaining physical touch status as open."""
    data = json.loads((BASE / "settings453-layout.json").read_text())
    if any((data.get("status") != "PASS", data.get("controls") != 20,
            data.get("sections") != 6, data.get("minimum_height") != 48,
            data.get("physical_touch_tested") is not False)):
        raise ValueError("Settings source-only geometry misreported")
    if len(data["rows"]) != 20:
        raise ValueError("Only partial Settings touch rects were recorded")


def main() -> None:
    """Attest source-bound host evidence without connecting to hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source()
    host()
    layout()
    logger.info("R43313_SETTINGS453=HOST_PASS "
                "controls20 taps200 sections256 physical=NO_GO ota=0")


if __name__ == "__main__":
    main()
