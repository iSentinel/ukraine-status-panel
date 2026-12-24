#!/usr/bin/env python3
"""Validate future-only Shelly Web configuration names and safe defaults."""

import argparse
from pathlib import Path

from loguru import logger
import yaml


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = (ROOT / "prototypes/shelly-multimodel/"
            "shelly_web_settings.stage.yaml")
UI = ROOT / "prototypes/shelly-multimodel/shelly_ui_stage.h"
FROZEN = ROOT / "firmware/ukraine-status-panel.yaml"
EXPECTED = {
    "Shelly Model": ["Unconfigured", "Pro EM-50", "Pro 3EM",
                     "Pro 3EM 3CT63"],
    "Shelly Meter Profile": ["Unconfigured", "EM1", "Triphase"],
    "Shelly Phase": ["None", "A", "B", "C"],
    "Shelly Mains Channel": ["None", "Channel 0", "Channel 1", "Channel 2"],
}


def verify():
    """Ensure the future fragment cannot activate current live settings."""
    config = yaml.safe_load(SETTINGS.read_text())
    entries = config.get("select", [])
    assert len(entries) == len(EXPECTED)
    assert len({entry["id"] for entry in entries}) == len(entries)
    by_name = {entry["name"]: entry for entry in entries}
    assert set(by_name) == set(EXPECTED)
    src = UI.read_text()
    for name, options in EXPECTED.items():
        entry = by_name[name]
        assert entry["options"] == options
        assert entry["entity_category"] == "config"
        assert entry["restore_value"] is True
        assert entry["optimistic"] is True
        assert "set_action" not in entry
        assert entry["web_server"]["sorting_group_id"] == "web_group_shelly"
        for option in options:
            assert f'"{option}"' in src or option in ("Unconfigured", "None")
    assert by_name["Shelly Model"]["initial_option"] == "Unconfigured"
    assert by_name["Shelly Meter Profile"]["initial_option"] == "Unconfigured"
    assert by_name["Shelly Phase"]["initial_option"] == "None"
    assert by_name["Shelly Mains Channel"]["initial_option"] == "None"
    frozen = FROZEN.read_text()
    assert "shelly_ui_stage.h" not in frozen
    assert "web_shelly_model" not in frozen
    assert "web_shelly_profile" not in frozen
    logger.info("SHELLY_WEB_UI_STAGE_NATIVE=PASS four guarded selects")


def main():
    """Inspect future source only; never contact or flash hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify()


if __name__ == "__main__":
    main()
