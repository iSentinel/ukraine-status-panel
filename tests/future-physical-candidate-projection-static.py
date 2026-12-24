#!/usr/bin/env python3
"""Validate the checkpoint-selected future candidate without a version pin."""

import argparse
import importlib.util
import json
import re
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION = ROOT / "firmware/ukraine-status-panel-production.yaml"
STATE = ROOT / ".work-state/firmware-progress.json"
data = json.loads(STATE.read_text())
stages = [(v["completed_at"], v["profile"]) for k, v in data.items()
          if k.startswith("future_") and "_isolated_source_projection_" in k
          and isinstance(v, dict) and v.get("status") == "completed"
          and v.get("profile") and v.get("completed_at")]
assert stages, "Missing completed future candidate checkpoint"
FUTURE = (ROOT / max(stages)[1]).resolve()
assert FUTURE.parent == (ROOT / "firmware").resolve()


def generator():
    """Load the real projection generator for its API-action guard."""
    path = ROOT / "scripts/generate-private-production.py"
    spec = importlib.util.spec_from_file_location("usp_prod_generator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ordinary_before_later_qr(ordinary):
    """Compare frozen candidates against production before the QR feature."""
    if "settings_web_qr_large" not in ordinary:
        return ordinary
    path = ROOT / "scripts/generate-public-first-flash.py"
    spec = importlib.util.spec_from_file_location("usp_frozen_qr_strip", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.strip_webui_qr(ordinary)


def verify_isolation():
    """Only version/build may differ from the original frozen baseline."""
    ordinary, future = PRODUCTION.read_text(), FUTURE.read_text()
    baseline = ordinary_before_later_qr(ordinary)
    pattern = r'(?m)^  firmware_version: "([^"]+)"$'
    version = re.search(pattern, future).group(0)
    old = re.search(pattern, ordinary).group(0)
    planned = re.search(pattern, future).group(1)
    assert FUTURE.name.endswith("physical-candidate-" + planned + ".yaml")
    build_id = planned.removesuffix("-dev").replace(".", "-")
    build = f"  build_path: .esphome/build/usp-physical-candidate-{build_id}\n"
    assert future.count(version) == 1
    assert future.count(build) == 1
    assert ordinary.count(old) == 1
    assert future.replace(version, old).replace(build, "") == baseline
    assert generator().action_names(future) == []


def verify_safety():
    """Keep authenticated API, Web OTA off and all RGB sensors read-only."""
    text = FUTURE.read_text()
    assert "api:\n  reboot_timeout: 0s\n  encryption:\n" in text
    assert "key: !secret api_encryption_key" in text
    assert "ota:\n  - platform: esphome\n    encryption: {}" in text
    assert "  ota: false\n  auth:\n" in text
    assert "boot_is_good_after: 1min" in text
    assert "boot_is_good_on_shutdown: false" in text
    names = (
        "lcd_rgb_late_frame_confirmations",
        "lcd_rgb_hard_restart_attempts",
        "lcd_logical_page_index",
    )
    for name in names:
        assert text.count("    id: " + name + "\n") == 1
        block = text.split("    id: " + name + "\n", 1)[1]
        block = block.split("\n  - platform:", 1)[0]
        assert "entity_category: diagnostic" in block
        assert "update_interval: 10s" in block


def main():
    """Check source only, without compiling or contacting the panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify_isolation()
    verify_safety()
    logger.info("FUTURE_PROFILE_PROJECTION=PASS "
                "frozen_version_and_build_path=True "
                "later_webui_qr_excluded=True device_contact=False")


if __name__ == "__main__":
    main()
