#!/usr/bin/env python3
"""Reject wrong ESPHome, LVGL, ESP-IDF and legacy CI toolchain versions."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check-esphome451-preview-toolchain.py"
SAVED = ROOT / ("artifacts/review433-pro3em-phase-quality451-"
                "20261119/preview-toolchain-check.json")


def module():
    """Load host-only toolchain checker without running its CLI."""
    spec = importlib.util.spec_from_file_location("preview451_toolchain", SCRIPT)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def reject(call) -> int:
    """Require all incorrect source and environment models to fail."""
    try:
        call()
    except (ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Toolchain mismatch was accepted")


def negative_cases(gate) -> int:
    """Test six independent build-metadata and release-policy mutations."""
    version = "Version: 2026.11.0"
    lvgl = gate.LVGL.read_text()
    project = json.loads(gate.PROJECT.read_text())
    runner = gate.RUNNER.read_text()
    count = reject(lambda: gate.validate(
        "Version: 2026.10.2", lvgl, project, runner))
    replaced = lvgl.replace("#define LVGL_VERSION_MINOR 6",
                            "#define LVGL_VERSION_MINOR 5")
    count += reject(lambda: gate.validate(version, replaced, project, runner))
    for field, value in (("target", "esp32"),
                         ("project_version", "2026.10.2"),
                         ("idf_path", "/root/idf/frameworks/5.5.5")):
        fake = deepcopy(project)
        fake[field] = value
        count += reject(lambda p=fake:
                        gate.validate(version, lvgl, p, runner))
    bad_runner = runner.replace(
        'EXPECTED_ESPHOME_VERSION="2026.10.2"',
        'EXPECTED_ESPHOME_VERSION="2026.11.0"')
    count += reject(lambda: gate.validate(
        version, lvgl, project, bad_runner))
    return count


def main() -> None:
    """Prove preview migration without changing the production CLI pin."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = module()
    saved = json.loads(SAVED.read_text())
    current = gate.collect()
    for key in ("status", "esphome_version", "lvgl_version",
                "esp_idf_version", "preview_project_description_sha256",
                "preview_lvgl_header_sha256"):
        if saved[key] != current[key]:
            raise ValueError("Saved toolchain source binding changed")
    assert current["software_release_go"] is False
    assert negative_cases(gate) == 6
    logger.info("ESPHOME451_PREVIEW_TOOLCHAIN_NATIVE=PASS mutations=6 "
                "production_pin=2026.10.2 preview=2026.11.0 ota=0")


if __name__ == "__main__":
    main()
