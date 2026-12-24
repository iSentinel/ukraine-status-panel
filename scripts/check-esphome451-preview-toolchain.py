#!/usr/bin/env python3
"""Validate isolated ESPHome 2026.11 / LVGL 9.6 preview toolchain."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ESPHOME = Path("/opt/esphome-2026.11.0/bin/esphome")
BUILD = ROOT / ("firmware/.esphome/.esphome/build/"
                "usp-pro3em-phase-quality-preview-0-115-451")
STAGE = ROOT / "artifacts/review433-pro3em-phase-quality451-20261119"
MANIFEST = STAGE / "frozen-451/build-evidence.json"
LVGL = BUILD / "managed_components/lvgl__lvgl/include/lvgl/lv_version.h"
PROJECT = BUILD / "build/project_description.json"
RUNNER = ROOT / "scripts/run-regression.sh"


def expected() -> dict:
    """Read the already pinned full .451 compile and source manifest."""
    data = json.loads(MANIFEST.read_text())
    if data["candidate"] != "0.115.451-dev" or data["release_go"]:
        raise ValueError("Unexpected firmware .451 release status")
    return data


def validate(version: str, lvgl: str, project: dict, runner: str) -> None:
    """Separate preview versions from historical production defaults."""
    if version.strip() != "Version: 2026.11.0":
        raise ValueError("Preview ESPHome is not exactly 2026.11.0")
    expected_lvgl = (
        "#define LVGL_VERSION_MAJOR 9",
        "#define LVGL_VERSION_MINOR 6",
        "#define LVGL_VERSION_PATCH 0",
    )
    if any(row not in lvgl for row in expected_lvgl):
        raise ValueError("Preview LVGL header is not exactly 9.6.0")
    if (project.get("target") != "esp32s3"
            or project.get("project_version") != "2026.11.0"
            or not str(project.get("idf_path", "")).endswith("/5.5.6")):
        raise ValueError("Preview project does not use ESP-IDF 5.5.6")
    for marker in ('PINNED_ESPHOME_BIN="/opt/esphome-2026.10.2/bin/esphome"',
                   'EXPECTED_ESPHOME_VERSION="2026.10.2"'):
        if marker not in runner:
            raise ValueError("Historical production regression pin changed")


def collect() -> dict:
    """Inspect local toolchain and artifacts, never compile or deploy."""
    if not ESPHOME.is_file():
        raise ValueError("ESPHome 2026.11 executable is absent")
    version = subprocess.run(
        [str(ESPHOME), "version"], capture_output=True, text=True,
        timeout=30, check=True).stdout
    lvgl = LVGL.read_text()
    project = json.loads(PROJECT.read_text())
    validate(version, lvgl, project, RUNNER.read_text())
    manifest = expected()
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "ESPHOME451_PREVIEW_TOOLCHAIN_PASS_PRODUCTION_PIN_UNCHANGED",
        "esphome_executable": str(ESPHOME),
        "esphome_version": version.strip(),
        "lvgl_version": "9.6.0",
        "esp_idf_version": "5.5.6",
        "target": "esp32s3",
        "candidate": manifest["candidate"],
        "preview_project_description_sha256": sha256(PROJECT.read_bytes()).hexdigest(),
        "preview_lvgl_header_sha256": sha256(LVGL.read_bytes()).hexdigest(),
        "legacy_regression_toolchain": "2026.10.2",
        "software_release_go": False,
        "device_builder_switched": False,
        "ota_attempts": 0,
    }


def main() -> None:
    """Show the independent .451 toolchain without touching hardware."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = collect()
    if args.output is not None:
        if args.output.exists() or not args.output.parent.is_dir():
            parser.error("Output must be new and parent must exist")
        with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                              os.O_WRONLY, 0o600), "w") as output:
            json.dump(report, output, indent=2, ensure_ascii=False)
            output.write("\n")
    logger.info("ESPHOME451_TOOLCHAIN=PASS ESPHome={} LVGL={} "
                "IDF={} production_default_unchanged=1",
                report["esphome_version"], report["lvgl_version"],
                report["esp_idf_version"])


if __name__ == "__main__":
    main()
