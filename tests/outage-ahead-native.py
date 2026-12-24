#!/usr/bin/env python3
"""Check that the next outage is also looked for in tomorrow's schedule.

Needs g++. Prints PASS when the rules work and the profile uses them.
"""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / (
    "firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
)
CLIENT = ROOT / (
    "migrations/r43305-power-view456/components/usp_outage/outage_client.cpp"
)


def check_rules() -> None:
    """Build and run the C++ checks."""
    with TemporaryDirectory(prefix="usp-outage-ahead-") as folder:
        program = Path(folder) / "check"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I",
             str(ROOT / "include"),
             str(ROOT / "tests/outage-ahead-native.cpp"),
             "-o", str(program)], check=True, timeout=60)
        subprocess.run([str(program)], check=True, timeout=20)


def check_wiring() -> None:
    """The screens use the new text and a missing tomorrow is accepted."""
    profile = PROFILE.read_text(encoding="utf-8")
    assert "usp_outage_ahead::home(view, minute, lang)" in profile
    assert "usp_outage_ahead::power(view, minute, lang)" in profile
    assert "usp_outage_ahead::summary(view, lang)" in profile
    assert "view, lang, ESPTime::timezone_offset())" in profile
    # The colour names sit at the bottom of the card and must fit into it.
    assert "resize(id(lcd_power_lower_panel), full ? 284 : 236);" in profile
    client = CLIENT.read_text(encoding="utf-8")
    assert 'if (root["tomorrow"].isNull()) {' in client


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_rules()
    check_wiring()
    logger.info("OUTAGE_AHEAD=PASS")
