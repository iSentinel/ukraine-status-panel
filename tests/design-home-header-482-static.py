#!/usr/bin/env python3
"""Check the Home header of the .482 candidate: no overlaps, old places.

tests/home-header-layout.py checks only the main profile. This test runs
the same rules on the .482 candidate, and one more: the E1 region strip
takes the place of the hidden device name, so it must stay above the
cards and keep an 8 px gap to every other header item.

No hardware is needed; the test only reads the YAML file.
"""
import argparse
import importlib.util
import itertools
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = (
    ROOT / "firmware/ukraine-status-panel-design-polish-preview-0.115.482-dev.yaml"
)
STRIP = "dashboard_region_strip"
HIDDEN_NAME = "dashboard_brand_label"


def load(name, path):
    """Import another test file as a module, to reuse its rules."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def home_rows(reader, yaml_path, names):
    """Return the named widgets that sit directly on the Home page."""
    config = reader.config(yaml_path)
    page = next(
        p for p in config["lvgl"][0]["pages"] if p["id"] == "page_home"
    )
    rows = {}
    for widget in page["widgets"]:
        for kind in ("label", "obj", "button"):
            row = widget.get(kind)
            if row is not None and row.get("id") in names:
                rows[row["id"]] = row
    return rows


def check_strip(layout, rows):
    """Require the strip in the row, 8 px away from every visible item."""
    strip = rows.pop(STRIP)
    assert rows.pop(HIDDEN_NAME).get("hidden") is True
    assert 12 <= strip["x"] and strip["x"] + strip["width"] <= 1012
    # Two text lines need 52 px, so the strip may pass the 56 px row
    # line, but it must stay at least 4 px above the cards (y = 64).
    assert 0 <= strip["y"] and strip["y"] + strip["height"] <= 60
    for row in rows.values():
        # Old code shows the Wi-Fi badge anyway, so nothing may hide here.
        assert not row.get("hidden"), row["id"]
    for first, second in itertools.combinations([strip, *rows.values()], 2):
        assert not layout.overlaps(first, second), (first["id"], second["id"])
        left, right = sorted((first, second), key=lambda r: r["x"])
        gap = right["x"] - left["x"] - left["width"]
        assert gap >= 8, (left["id"], right["id"], gap)


def main():
    """Run the shared header rules and the strip rule on the candidate."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--yaml", type=Path, default=CANDIDATE,
        help="profile to check (default: the .482 candidate)",
    )
    yaml_path = parser.parse_args().yaml.resolve()
    layout = load("home_header_layout", ROOT / "tests/home-header-layout.py")
    reader = load("settings_layout", ROOT / "tests/settings-touch-layout.py")
    # Point the shared rules at the candidate instead of the main profile.
    layout.widgets = lambda: home_rows(reader, yaml_path, layout.NAMES)
    layout.verify()
    names = (*layout.NAMES, STRIP)
    check_strip(layout, home_rows(reader, yaml_path, names))
    logger.info("DESIGN_HOME_HEADER_482=PASS slots8 strip_in_name_place gap8")


if __name__ == "__main__":
    main()
