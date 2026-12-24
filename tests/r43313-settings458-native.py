#!/usr/bin/env python3
"""Attest exact .458 Settings/feedback and native-LVGL hitbox acceptance."""

import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ("firmware/ukraine-status-panel-room-palette-"
                 "pilot-preview-0.115.458-dev.yaml")
MAIN = ROOT / ("firmware/.esphome/.esphome/build/"
               "usp-room-palette-pilot-preview-0-115-458/src/main.cpp")
BASE = ROOT / ("artifacts/review433-r43312-room-palette458-20261120/"
               "settings458-qa")
SHA = {
    SOURCE: "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a",
    MAIN: "3d585076c79b0c3e262d109b8d3c30e0032f1fd30b82f852ecc12ccad19019d7",
}


def load(name: str, filename: str):
    """Load the exact existing source parser or settings feedback checker."""
    path = ROOT / "tests" / filename
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pinned() -> None:
    """Reject stale YAML or C++ evidence from an earlier Settings profile."""
    for file, expected in SHA.items():
        if sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError("Settings .458 source or generated C++ drifted")


def host_evidence(layout) -> None:
    """Bind 20 actual touch rectangles to the previously accepted baseline."""
    actual = json.loads((BASE / "settings458-geometry.json").read_text())
    reference = json.loads((ROOT / "artifacts/review433-settings453-20261119/"
                            "settings453-layout.json").read_text())
    if actual != layout.evidence(SOURCE) or actual["rows"] != reference["rows"]:
        raise ValueError("Host Settings hitboxes differ from exact .458 YAML")
    if actual["controls"] != 20 or actual["minimum_height"] != 48:
        raise ValueError("Missing 20 Settings controls or 48px touch minimum")
    folder = BASE / "host-lvgl96"
    touches = (folder / "result.log").read_text()
    sections = (folder / "sections-result.log").read_text()
    required = ("SETTINGS_TOUCH_LVGL=PASS controls=20",
                "tap_cases=200", "outside_cases=40",
                "button_drags_cancel=20", "background_swipes=20",
                "physical_touch=not_tested")
    if not all(part in touches for part in required):
        raise ValueError("Actual LVGL 9.6 touch acceptance incomplete")
    if not all(part in sections for part in (
            "SETTINGS_SECTIONS_LVGL=PASS", "selections256",
            "exclusive6", "hidden_clicks0")):
        raise ValueError("Real LVGL 9.6 section routing acceptance incomplete")


def reject_geometry(layout, geometry, rows, modify) -> int:
    """Reject a deliberately unsafe touch rectangle or hidden panel."""
    unsafe = deepcopy(rows)
    modify(unsafe)
    try:
        layout.check_controls(unsafe, geometry)
        layout.check_separation(unsafe, geometry)
    except (AssertionError, KeyError, ValueError):
        return 1
    raise ValueError("Unsafe Settings touch control regression accepted")


def geometry_mutations(layout) -> int:
    """Detect six regressions in active buttons, slider and six sections."""
    geometry = load("settings458_geometry", "weather-touch-layout.py")
    rows = layout.items(SOURCE)
    cases = (
        lambda a: a["settings_sound_toggle_button"]["widget"].update(height=44),
        lambda a: a["settings_buzzer_test_button"]["widget"].update(width=46),
        lambda a: a["settings_backlight_slider"]["widget"].update(height=32),
        lambda a: a["settings_backlight_slider"]["widget"].update(max_value=99),
        lambda a: a["settings_section_sound"]["widget"].update(on_click=[]),
        lambda a: a["settings_sound_panel"]["widget"].update(hidden=False),
    )
    return sum(reject_geometry(layout, geometry, rows, change) for change in cases)


def sound_feedback_dispatch(feedback, text: str) -> None:
    """Require a real Settings feedback action, not a misleading prefix."""
    script = feedback.block(text, "set_sound_enabled")
    call = "id(render_settings_change_feedback).execute("
    if script.count(call) != 1:
        raise ValueError("Sound Settings save feedback no longer dispatched")


def feedback_mutations(feedback) -> int:
    """Reject two lost save-feedback visual states without altering .458."""
    text = SOURCE.read_text()
    tests = (
        ("settings_sound_feedback", "label:", "y: 152", "y: 142"),
        ("set_sound_enabled", None, "render_settings_change_feedback",
         "render_settings_change_feedback_disabled"),
    )
    rejected = 0
    for name, kind, before, after in tests:
        part = feedback.block(text, name, kind)
        if part.count(before) != 1:
            raise ValueError("Settings mutation anchor differs from .458")
        changed = text.replace(part, part.replace(before, after))
        try:
            feedback.check_layout(changed)
            sound_feedback_dispatch(feedback, changed)
        except (AssertionError, ValueError):
            rejected += 1
    return rejected


def main() -> None:
    """Use actual host results; never claim physical GT911 acceptance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    pinned()
    layout = load("settings458_layout", "settings-touch-layout.py")
    feedback = load("settings458_feedback", "settings-change-feedback-native.py")
    feedback.check_layout(SOURCE.read_text())
    sound_feedback_dispatch(feedback, SOURCE.read_text())
    feedback.check_text()
    host_evidence(layout)
    count = geometry_mutations(layout) + feedback_mutations(feedback)
    if count != 8:
        raise ValueError("Settings .458 mutation coverage incomplete")
    logger.info("R43313_SETTINGS458=SOURCE_HOST_LVGL96_PASS "
                "controls=20 sections=6 real_lvgl_taps=200 "
                "negative_mutations=8 physical_touch=NO_GO ota=0")


if __name__ == "__main__":
    main()
