#!/usr/bin/env python3
"""Audit QA-only Shelly Web controls and generated component bindings."""

import argparse
from pathlib import Path

from loguru import logger
import yaml


ROOT = Path(__file__).resolve().parents[1]
CONTROLS = ROOT / "prototypes/shelly-multimodel/shelly_web_controls.qa.yaml"
GENERATED = (ROOT / "firmware/.esphome/build/usp-panel-shelly-qa/"
             "src/main.cpp")
EXPECTED = {
    "qa_shelly_model": "set_model",
    "qa_shelly_profile": "set_profile",
    "qa_shelly_channel": "set_channel",
    "qa_shelly_phase": "set_phase",
}
BASE = ROOT / "firmware/ukraine-status-panel.yaml"


def inspect_controls():
    """Check QA-only selects, restore policy, and distinct C++ setters."""
    payload = yaml.safe_load(CONTROLS.read_text())
    items = payload["select"]
    by_id = {entry["id"]: entry for entry in items}
    assert set(by_id) == set(EXPECTED)
    assert len(items) == len(EXPECTED)
    for key, method in EXPECTED.items():
        entry = by_id[key]
        assert entry["restore_value"] is True
        assert entry["optimistic"] is True
        assert entry["initial_option"] in entry["options"]
        assert entry["web_server"]["sorting_group_id"] == "web_group_shelly"
        assert entry["set_action"][0]["lambda"] == (
            f"id(shelly_next_stage).{method}(x);")
    host = payload["text"][0]
    assert host["id"] == "qa_shelly_host"
    assert host["initial_value"] == "" and host["restore_value"] is True
    assert host["set_action"][0]["lambda"] == (
        "id(shelly_next_stage).set_host(x);")


def inspect_safety():
    """Forbid activation or modifying existing firmware's main YAML."""
    source = CONTROLS.read_text()
    assert "set_enabled" not in source
    assert "set_host_confirmed" not in source
    assert "Shelly.SetProfile" not in source
    assert "esp_http_client" not in source
    assert "qa_shelly_model" not in BASE.read_text()
    boot = yaml.safe_load(source)["esphome"]["on_boot"][0]
    action = boot["then"][0]["lambda"]
    for field, method in EXPECTED.items():
        assert f"set_{method.removeprefix('set_')}" in action
        assert f"id({field}).current_option()" in action
    assert "id(qa_shelly_host).state" in action


def inspect_generated():
    """Verify ESPHome emitted controls and their C++ call sites."""
    assert GENERATED.exists(), "QA firmware must be built first"
    text = GENERATED.read_text()
    for key, method in EXPECTED.items():
        assert key in text
        assert method in text
    assert "qa_shelly_host" in text
    assert "shelly_next_stage" in text


def main():
    """Validate source-only or source+generated QA Web controls."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-generated", action="store_true")
    args = parser.parse_args()
    inspect_controls()
    inspect_safety()
    if args.require_generated:
        inspect_generated()
    logger.info("SHELLY_NEXT_WEB_QA=PASS generated={}",
                args.require_generated)


if __name__ == "__main__":
    main()
