#!/usr/bin/env python3
"""Exact .458 Home/Power time and confidence source, native and negative QA."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import re

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ("firmware/ukraine-status-panel-room-palette-"
                 "pilot-preview-0.115.458-dev.yaml")
MAIN = ROOT / ("firmware/.esphome/.esphome/build/"
               "usp-room-palette-pilot-preview-0-115-458/src/main.cpp")
MODEL = ROOT / "include/usp_power_timeline.h"
SHA = {
    SOURCE: "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a",
    MAIN: "3d585076c79b0c3e262d109b8d3c30e0032f1fd30b82f852ecc12ccad19019d7",
    MODEL: "1125c06dae1476845c803f3994094eee31c2edc72bfd1107b82506b55a7529b1",
}


def sections(text: str) -> tuple:
    """Separate Home and Power paint scripts to require one view in each."""
    first = text.index("  - id: refresh_dashboard_outage_ui\n")
    middle = text.index("  - id: refresh_dashboard_history_ui\n", first)
    start = text.index("  - id: refresh_outage_ui\n", middle)
    end = text.index("  - id: refresh_history_ui\n", start)
    return text[first:middle], text[start:end]


def check_generated() -> None:
    """Bind real C++ to current source and preserved timeline model."""
    for path, expected in SHA.items():
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Source-bound Home/Power proof SHA drifted")
    body = MAIN.read_text()
    if body.count("outage_client->power_view_frame()") != 2:
        raise ValueError("Generated Home and Power no longer use atomic view")


def structure(text: str) -> None:
    """Require both paint paths to hide missing data and avoid confident stale."""
    home, power = sections(text)
    for fragment in (home, power):
        if (fragment.count("id(outage_client).power_view_frame()") != 1
                or fragment.count("id(outage_client).") != 1
                or fragment.count("view.timeline.confirmed") != 1
                or fragment.count("view.timeline.valid") < 2):
            raise ValueError("Outage paint mixes unrelated epochs or quality")
    required_home = (
        "if (!now.is_valid() || !view.timeline.valid) {",
        "18 + (360 * minute) / 1440",
        "view.timeline, segments, 18, 360, view.timeline.valid",
        "view.timeline.confirmed, usp_power_timeline::HOME_GREEN",
    )
    required_power = (
        "const bool show = now.is_valid() && view.timeline.valid;",
        "usp_power_timeline::power_now(minute)",
        "!= position.outline", "!= position.marker",
        "view.timeline, segments, 20, 900, view.timeline.valid",
        "view.timeline.confirmed, usp_power_timeline::POWER_GREEN",
        "usp_power_atomic_text457::provider_color(view)",
    )
    if any(value not in home for value in required_home):
        raise ValueError("Home marker, segment or quality source changed")
    if any(value not in power for value in required_power):
        raise ValueError("Power marker, segment or quality source changed")


def old_layout_compat(text: str) -> str:
    """Translate only obsolete test variable spelling, not actual UI rules."""
    source = text
    for left, width in ((18, 360), (20, 900)):
        pattern = (r"usp_outage_segments::render_frame\(\s*view\.timeline,"
                   rf" segments, {left}, {width}, view\.timeline\.valid\);")
        new = f"render_frame(frame, segments, {left}, {width}, frame.valid)"
        source, count = re.subn(pattern, new, source)
        if count != 1:
            raise ValueError("Missing exactly one Home/Power segment render")
    pattern = r"usp_power_timeline::background\(\s*view\.timeline\.confirmed,"
    source, count = re.subn(pattern, "background(frame.confirmed,", source)
    if count != 2:
        raise ValueError("Home and Power no longer both test confirmed status")
    return source


def model():
    """Load the established full-day fixture rather than copy its arithmetic."""
    path = ROOT / "tests/power-timeline-native.py"
    spec = importlib.util.spec_from_file_location("power458_model", path)
    qa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qa)
    return qa


def mutations(text: str) -> int:
    """Reject eight misleading Home/Power time and source-quality regressions."""
    changes = (
        ("id(outage_client).power_view_frame()", "id(outage_client).today_slot_frame()"),
        ("view.timeline.confirmed, usp_power_timeline::HOME_GREEN",
         "true, usp_power_timeline::HOME_GREEN"),
        ("view.timeline.confirmed, usp_power_timeline::POWER_GREEN",
         "true, usp_power_timeline::POWER_GREEN"),
        ("const bool show = now.is_valid() && view.timeline.valid;",
         "const bool show = now.is_valid();"),
        ("if (!now.is_valid() || !view.timeline.valid) {",
         "if (!now.is_valid()) {"),
        ("!= position.outline", "!= position.marker"),
        ("usp_power_atomic_text457::provider_color(view)", "0x4ADE80"),
        ("view.timeline, segments, 20, 900, view.timeline.valid",
         "view.timeline, segments, 20, 900, true"),
    )
    rejected = 0
    for before, after in changes:
        if text.count(before) not in (1, 2):
            raise ValueError("Exact Home/Power mutation source drifted")
        try:
            modified = text.replace(before, after, 1)
            structure(modified)
            old_layout_compat(modified)
        except ValueError:
            rejected += 1
    return rejected


def main() -> None:
    """Qualify full-day host behavior, not LCD optics or real touch."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_generated()
    text = SOURCE.read_text()
    structure(text)
    qa = model()
    qa.check_layout(old_layout_compat(text))
    qa.check_model()
    if mutations(text) != 8:
        raise ValueError("Power time/quality regression was accepted")
    logger.info("R43314_HOME_POWER458=SOURCE_HOST_PASS "
                "minute_positions=1441 legends=12 snapshots=2 "
                "mutations=8 optical=NO_GO ota=0")


if __name__ == "__main__":
    main()
