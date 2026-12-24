#!/usr/bin/env python3
"""Bind QR433 outage redraw optimization to the correct source and build."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / (
    "firmware/ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml"
)
PRODUCTION = ROOT / (
    "firmware/ukraine-status-panel-outage-redraw-r2-production-0.115.433-dev.yaml"
)
HEADER = ROOT / "components/variants/qr433/usp_outage_segments.h"
PROOF = ROOT / "artifacts/outage-redraw-433-20261117/targeted.json"


def check():
    """Require identical version/build roots and no setter for unchanged data."""
    source = SOURCE.read_text()
    production = PRODUCTION.read_text()
    header = HEADER.read_text()
    manifest = json.loads(
        (ROOT / ".work-state/active-firmware-release.json").read_text()
    )
    version = manifest["version"]
    assert f'firmware_version: "{version}"' in source
    assert f'firmware_version: "{version}"' in production
    build = "build_path: .esphome/build/usp-outage-redraw-r2-0-115-433"
    assert build in source and build in production
    assert "usp_outage_segments.h" in source
    assert "usp_outage_segments.h" in production
    for getter, setter in (
        ("lv_obj_get_style_x", "lv_obj_set_x"),
        ("lv_obj_get_style_width", "lv_obj_set_width"),
        ("lv_obj_get_style_bg_color", "lv_obj_set_style_bg_color"),
    ):
        assert header.index(getter) < header.index(setter)
    proof = json.loads(PROOF.read_text())
    assert proof["native"] == "PASS_MOCK_LVGL"
    assert proof["unchanged_segment_writes"] == 0
    return sha256(SOURCE.read_bytes()).hexdigest()


def main():
    """Verify QR433 source binding without calling the installed ESP32."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("R433_ACTIVE_QR433_TIMELINE_BINDING=PASS source_sha={}", check())


if __name__ == "__main__":
    main()
