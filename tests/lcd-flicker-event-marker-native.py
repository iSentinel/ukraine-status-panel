#!/usr/bin/env python3
"""Offline validation for explicit human LCD flicker markers."""

import importlib.util
from pathlib import Path

from loguru import logger


def load_marker():
    """Import a marker tool without submitting any device commands."""
    path = Path(__file__).with_name("lcd-flicker-event-marker.py")
    spec = importlib.util.spec_from_file_location("lcd_marker", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_time_conversion(module):
    """Accept offset-aware local time and reject ambiguous local time."""
    result = module.marker_record(
        "2026-11-06T17:20:11+02:00", False, "Home screen")
    assert result["kind"] == "human_visual_flicker_marker"
    assert result["timestamp_utc"] == "2026-11-06T15:20:11+00:00"
    assert result["source"] == "human_manual"
    assert result["device_contacted"] is False
    try:
        module.marker_record("2026-11-06T17:20:11", False, "")
    except ValueError:
        pass
    else:
        raise AssertionError("Timezone-free visual marker was accepted")


def main():
    """Run deterministic parsing checks without contacting a panel."""
    module = load_marker()
    test_time_conversion(module)
    logger.info("LCD_FLICKER_EVENT_MARKER_NATIVE=PASS localutc no_device")


if __name__ == "__main__":
    main()
