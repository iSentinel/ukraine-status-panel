#!/usr/bin/env python3
"""Validate source-only QA LCD telemetry and stale-image rejection."""

import argparse
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel-lcd-health-stage-qa.yaml"
HEADER = ROOT / "prototypes/lcd-next/esp_component/lvgl/lvgl_esphome.h"
GENERATED = (ROOT / "firmware/.esphome/build/usp-panel-lcd-health-qa/"
             "src/main.cpp")
GUARD = ROOT / "tests/lcd-health-qa-profile-static.py"
FIELDS = ("handlers", "attempted_renders", "completed_renders",
          "missing_ready", "slow_handlers", "max_handler_ms")


def load_guard():
    """Import the exact QA guard without executing its CLI."""
    spec = importlib.util.spec_from_file_location("qa_guard", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_sensors():
    """Require six diagnostic Native API entities, only in QA YAML."""
    text = YAML.read_text()
    generated = GENERATED.read_text()
    for field in FIELDS:
        ident = "qa_lcd_" + field
        assert text.count(f"id: {ident}\n") == 1
        assert text.count(f"qa_refresh_health().{field}") == 1
        assert f"template__{ident}__pstorage" in generated
        assert f"panel_lvgl->qa_refresh_health().{field}" in generated
    assert text.count("entity_category: diagnostic") == len(FIELDS)
    assert text.count("update_interval: 15s") == len(FIELDS)
    assert "qa_refresh_health()" in HEADER.read_text()
    assert not any(f"qa_lcd_{field}" in (
        ROOT / "firmware/ukraine-status-panel.yaml").read_text()
        for field in FIELDS)


def reject(function):
    """Require old or missing QA images to fail closed."""
    try:
        function()
    except ValueError:
        return
    raise AssertionError("Stale QA image was accepted")


def validate_recency(module):
    """Exercise timestamp and symlink guard with disposable files."""
    with TemporaryDirectory(prefix="usp-lcd-recency-") as folder:
        root = Path(folder)
        source, image = root / "source.cpp", root / "firmware.bin"
        source.write_text("new code")
        image.write_bytes(b"OLD_IMAGE")
        os.utime(image, ns=(1000000000, 1000000000))
        os.utime(source, ns=(2000000000, 2000000000))
        reject(lambda: module.validate_image_recency(image, (source,)))
        os.utime(image, ns=(3000000000, 3000000000))
        module.validate_image_recency(image, (source,))
        source.unlink()
        reject(lambda: module.validate_image_recency(image, (source,)))
        source.symlink_to(image)
        reject(lambda: module.validate_image_recency(image, (source,)))


def main():
    """Confirm generated sensors and fail-closed QA image provenance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    validate_sensors()
    validate_recency(load_guard())
    logger.info("LCD_HEALTH_QA_TELEMETRY_NATIVE=PASS sensors=6 "
                "stale_image_fail_closed")


if __name__ == "__main__":
    main()
