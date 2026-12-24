#!/usr/bin/env python3
"""Check exact .458 source navigation remains nonanimated until real LCD QA."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ("firmware/ukraine-status-panel-room-palette-"
                 "pilot-preview-0.115.458-dev.yaml")
MAIN = ROOT / ("firmware/.esphome/.esphome/build/"
               "usp-room-palette-pilot-preview-0-115-458/src/main.cpp")
PINS = {
    SOURCE: "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a",
    MAIN: "3d585076c79b0c3e262d109b8d3c30e0032f1fd30b82f852ecc12ccad19019d7",
}


def navigation(text: str) -> str:
    """Select only normal page navigation, excluding bounded opt-in probes."""
    start = text.index("  - id: navigate_lcd_page\n")
    end = text.index("\n  # M2 production fast-first-paint.", start)
    return text[start:end]


def source_contract(text: str) -> None:
    """Require default button/swipe paths with no implicit page animation."""
    if ("default_transition_length: 0s" not in text
            or "usp_transition_policy.h" in text
            or "- include/usp_swipe_navigation.h" not in text):
        raise ValueError("Animation enabled before R43308 physical LCD acceptance")
    block = navigation(text)
    if block.count("animation: NONE") != 11:
        raise ValueError("Normal page navigation animation policy changed")
    required = (
        "script.execute: show_home_fast",
        "id: page_alarms",
        "id: page_map_full",
        "id: page_weather_full",
        "page != 0 && page != 2",
    )
    if any(fragment not in block for fragment in required):
        raise ValueError("Normal page exit or direct navigation was lost")
    if block.count("usp_lcd_gesture::fullscreen_mode") < 3:
        raise ValueError("Optional fullscreen gesture routing was lost")
    if "LCD_SWIPE from=" not in text:
        raise ValueError("Swipe navigation removed from .458 source")


def mutators() -> tuple:
    """Exercise seven unsafe navigation and release-gate modifications."""
    return (
        ("all", "default_transition_length: 0s",
         "default_transition_length: 500ms"),
        ("nav", "animation: NONE", "animation: MOVE_LEFT"),
        ("nav", "script.execute: show_home_fast",
         "script.execute: refresh_weather_ui"),
        ("nav", "usp_lcd_gesture::fullscreen_mode",
         "false"),
        ("nav", "id: page_alarms", "id: page_map"),
        ("all", "- include/usp_swipe_navigation.h",
         "- include/usp_swipe_navigation_disabled.h"),
        ("all", "- include/usp_transition_probe.h",
         "- include/usp_transition_probe.h\n"
         "    - include/usp_transition_policy.h"),
    )


def negatives(text: str) -> int:
    """Require all modified source variants to fail the normal nav contract."""
    old = navigation(text)
    rejected = 0
    for area, before, after in mutators():
        context = old if area == "nav" else text
        if before not in context:
            raise ValueError("Navigation negative fixture anchor changed")
        if area == "nav":
            modified = text.replace(old, old.replace(before, after, 1))
        else:
            modified = text.replace(before, after, 1)
        try:
            source_contract(modified)
        except ValueError:
            rejected += 1
    return rejected


def native() -> None:
    """Run existing future-policy host tests without changing physical panel."""
    tests = ("r43316-transition-release-gate-native.py",
             "lcd-page-transition-total-native.py")
    for name in tests:
        outcome = subprocess.run(
            [sys.executable, str(ROOT / "tests" / name)],
            cwd=ROOT, capture_output=True, text=True, timeout=105)
        if outcome.returncode:
            raise ValueError("Existing transition host model failed: " + name)


def main() -> None:
    """Attest only .458 source and host future-model; leave GT911 optical open."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    for file, expected in PINS.items():
        if sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError("Exact .458 C++/YAML source SHA drifted")
    text = SOURCE.read_text()
    source_contract(text)
    native()
    if negatives(text) != 7:
        raise ValueError("Unsafe navigation release mutation was accepted")
    logger.info("R43316_TRANSITION458=SOURCE_HOST_PASS "
                "normal_animations=OFF nav_options=2 mutations=7 "
                "physical_lcd_gt911=NO_GO ota=0")


if __name__ == "__main__":
    main()
