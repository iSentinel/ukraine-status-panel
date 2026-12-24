#!/usr/bin/env python3
"""Check that every visible Home header slot is bounded and non-overlapping."""
import argparse
import importlib.util
import itertools
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
NAMES = (
    "dashboard_brand_label",
    "header_date_label",
    "header_clock_label",
    "dashboard_weather_button",
    "dashboard_wifi_badge",
    "dashboard_header_mains_caption",
    "dashboard_top_grid_label",
    "dashboard_language_label",
)


def load(name, path):
    """Import the established inert configuration reader."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def widgets():
    """Read positioned root widgets, including the interactive weather badge."""
    reader = load("settings_layout", ROOT / "tests/settings-touch-layout.py")
    config = reader.config(ROOT / "firmware/ukraine-status-panel.yaml")
    page = next(
        p for p in config["lvgl"][0]["pages"] if p["id"] == "page_home"
    )
    rows = {}
    for widget in page["widgets"]:
        for kind in ("label", "obj", "button"):
            row = widget.get(kind)
            if row is not None and row.get("id") in NAMES:
                rows[row["id"]] = row
    return rows


def overlaps(first, second):
    """Return True when two axis-aligned header rectangles intersect."""
    return not (
        first["x"] + first["width"] <= second["x"]
        or second["x"] + second["width"] <= first["x"]
        or first["y"] + first["height"] <= second["y"]
        or second["y"] + second["height"] <= first["y"]
    )


def verify():
    """Reject missing slots, overlap, implicit sizes or growth into page cards."""
    rows = widgets()
    assert set(rows) == set(NAMES)
    for name, row in rows.items():
        assert row["width"] > 0 and row["height"] > 0, name
        assert 12 <= row["x"] < row["x"] + row["width"] <= 1012, name
        assert 0 <= row["y"] < row["y"] + row["height"] <= 56, name
        if name == "dashboard_weather_button":
            assert row["pad_all"] == 0
            assert "on_click" in row
        else:
            expected_pad = 5 if name == "dashboard_wifi_badge" else 0
            assert row["pad_all"] == expected_pad, name
            assert row["long_mode"] == "DOT", name
            assert not any(k.startswith("on_") for k in row), name
    for first, second in itertools.combinations(rows.values(), 2):
        assert not overlaps(first, second), (first["id"], second["id"])
        left, right = sorted((first, second), key=lambda r: r["x"])
        if left["y"] < right["y"] + right["height"] and right["y"] < left["y"] + left["height"]:
            assert left["x"] + left["width"] + 8 <= right["x"], (
                left["id"], right["id"]
            )
    wifi = rows["dashboard_wifi_badge"]
    weather = rows["dashboard_weather_button"]
    assert weather["x"] == 596 and weather["width"] == 96
    assert wifi["x"] == 700 and wifi["width"] == 64
    assert weather["x"] + weather["width"] + 8 == wifi["x"]
    assert wifi["bg_opa"] == "100%"
    assert wifi["border_width"] == 1
    assert wifi["text"] == "WiFi"
    assert rows["header_clock_label"]["text"] == "--:--:--"
    assert rows["header_date_label"]["text"] == "--.--.----"
    return rows


def main():
    """Validate source layout without contacting the panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify()
    logger.info("HOME_HEADER_LAYOUT=PASS slots8 gap8 weather_wifi_separate")


if __name__ == "__main__":
    main()
