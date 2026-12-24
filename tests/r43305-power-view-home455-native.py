#!/usr/bin/env python3
"""Validate Home .455 source-only atomic Power view without claiming full Power UI."""

import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
DERIVER = ROOT / "scripts/derive-r43305-power-view-home455.py"
BASE = ROOT / ("firmware/ukraine-status-panel-outage-date-"
               "production-preview-0.115.454-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-power-view-"
                 "home-preview-0.115.455-dev.yaml")
TARGET_PIN = "64407f48ab00391ffa0909f1122cdd6f45e95c3a1c90259ce96c67cf49fd580a"


def load():
    """Import pure source generator without creating or overwriting files."""
    spec = importlib.util.spec_from_file_location("r43305_home455", DERIVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate(text: str, expected: str) -> None:
    """Keep one Home frame, private OTA and future Power page gap explicit."""
    if text != expected:
        raise ValueError("Source-only .455 has unexpected C++ or YAML edits")
    if text.count("power_view_frame()") != 1:
        raise ValueError("Home does not use exactly one atomic view")
    start = text.index("  - id: refresh_dashboard_outage_ui\n")
    end = text.index("  - id: refresh_dashboard_history_ui\n", start)
    home = text[start:end]
    if (home.count("id(outage_client).") != 1 or
            home.count("      - delay: 1ms") != 1 or
            home.count("render_frame(") != 1):
        raise ValueError("Home layout remains multi-generation")
    power = text[text.index("  - id: refresh_outage_ui\n"):
                 text.index("  - id: refresh_history_ui\n")]
    if ("today_slot_frame()" not in power
            or "power_view_frame()" in power):
        raise ValueError("Power page must remain explicitly pending")


def mutations(text: str, expected: str) -> int:
    """Reject eight plausible source, cache or status downgrade changes."""
    cases = (
        ("power_view_frame()", "today_slot_frame()"),
        ("../migrations/r43305-power-view/components",
         "../migrations/outage-date453/components"),
        ('  firmware_version: "0.115.455-dev"',
         '  firmware_version: "0.115.454-dev"'),
        ("  build_path: .esphome/build/usp-power-view-home-preview-0-115-455",
         "  build_path: .esphome/build/usp-outage-date-production-preview-0-115-454"),
        ("view.fetch_ok, static_cast", "true, static_cast"),
        ("render_frame(\n              view.timeline", "render_frame(\n              view"),
        ("const auto view = id(outage_client).power_view_frame();",
         "const auto view = id(outage_client).power_view_frame();\n"
         "          const auto old = id(outage_client).group_label();"),
        ("  - id: refresh_dashboard_outage_ui\n    mode: restart\n"
         "    then:\n      - delay: 1ms\n      - lambda: |-\n",
         "  - id: refresh_dashboard_outage_ui\n    mode: restart\n"
         "    then:\n      - delay: 1ms\n      - delay: 1ms\n"
         "      - lambda: |-\n"),
    )
    rejected = 0
    for before, after in cases:
        if text.count(before) != 1:
            raise ValueError("Source-only .455 mutation anchor changed")
        try:
            validate(text.replace(before, after), expected)
        except ValueError:
            rejected += 1
    return rejected


def main() -> None:
    """Verify source-only Home and run independent atomic concurrent host QA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = load()
    expected = tool.derived()
    actual = TARGET.read_text()
    if sha256(actual.encode()).hexdigest() != TARGET_PIN:
        raise ValueError("Pinned .455 Home YAML SHA drifted")
    validate(actual, expected)
    if mutations(actual, expected) != 8:
        raise ValueError("Untrusted Home migration was accepted")
    result = subprocess.run(
        [sys.executable, str(ROOT / "tests/r43305-power-view-atomic-native.py")],
        cwd=ROOT, capture_output=True, text=True, timeout=90)
    if result.returncode or "R43305_STAGED_POWER_VIEW=HOST_PASS" not in (
            result.stdout + result.stderr):
        raise ValueError("Real staged C++ atomic host QA failed")
    logger.info("R43305_HOME455_NATIVE=PARTIAL_PASS"
                " group_date_slots=ONE_FRAME"
                " mutants=8 power_page=OPEN full_binary=NO ota=0")


if __name__ == "__main__":
    main()
