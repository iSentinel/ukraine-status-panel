#!/usr/bin/env python3
"""Attest exactly scoped .454 OTA source-only preview and unsafe variants."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/derive-ota454-production-profile.py"
SOURCE = ROOT / ("firmware/ukraine-status-panel-outage-date-"
                 "safe-preview-0.115.453-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-outage-date-"
                 "production-preview-0.115.454-dev.yaml")
SOURCE_PIN = "5e5549da403c75b5c53b53badec149920e53729c45a57a6178242a025f95d329"
TARGET_PIN = "34f175478fb45a0b3b51ecacec5f4513b094bcdd6728edad9ac42c20ec81ed44"


def deriver():
    """Load pure profile derivation without changing source files."""
    spec = importlib.util.spec_from_file_location("ota454_derive", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def check_source(tool) -> str:
    """Require the exact one-action-block delta and frozen .453 source."""
    old = SOURCE.read_text()
    actual = TARGET.read_text()
    if sha256(old.encode()).hexdigest() != SOURCE_PIN:
        raise ValueError("Frozen .453 YAML changed")
    if sha256(actual.encode()).hexdigest() != TARGET_PIN:
        raise ValueError("Derived .454 source changed")
    if tool.derived(old) != actual:
        raise ValueError("Unreviewed changes in .454 YAML")
    if (old.count("    - action:") != 93
            or actual.count("    - action:") != 0):
        raise ValueError("Preview diagnostic API actions were not removed")
    tool.ensure_private_profile(TARGET, actual)
    return actual


def reject_policy(tool, text: str) -> int:
    """Reject changed transport, rollback, web OTA and API actions."""
    changes = (
        ("ota:\n  - platform: esphome\n    encryption: {}\n", ""),
        ("ota:\n  - platform: esphome\n    encryption: {}\n",
         "ota:\n  - platform: web_server\n    encryption: {}\n"),
        ("    encryption: {}\n", "    encryption: false\n"),
        ("    encryption: {}\n", "    encryption: null\n"),
        ("ota:\n  - platform: esphome\n    encryption: {}\n",
         "ota:\n  - platform: esphome\n    encryption: {}\n"
         "  - platform: esphome\n    encryption: {}\n"),
        ("  enable_ota_rollback: true", "  enable_ota_rollback: false"),
        ("  ota: false", "  ota: true"),
        ("api:\n", "api:\n  actions: []\n"),
        ("safe_mode:\n", "safe_mode:\n  disabled: true\n"),
    )
    count = 0
    for before, after in changes:
        if text.count(before) != 1:
            raise ValueError("OTA negative mutation anchor drifted")
        altered = text.replace(before, after)
        try:
            tool.ensure_private_profile(TARGET, altered)
        except RuntimeError:
            count += 1
    return count


def reject_derivation(tool) -> int:
    """Reject source drift, wrong derivation version and duplicate blocks."""
    original = SOURCE.read_text()
    wrong = (
        original.replace('  firmware_version: "0.115.453-dev"',
                         '  firmware_version: "0.115.452-dev"'),
        original.replace("    - action:", "    - action: extra", 1),
    )
    count = 0
    for text in wrong:
        try:
            tool.derived(text)
        except ValueError:
            count += 1
    return count


def main() -> None:
    """Review .454 software policy only, never run ESP32 compile or OTA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = deriver()
    target = check_source(tool)
    count = reject_policy(tool, target) + reject_derivation(tool)
    if count != 11:
        raise ValueError("A dangerous .454 profile variant was accepted")
    logger.info("OTA454_PRODUCTION_SOURCE_NATIVE=PASS"
                " source_scope=1 mutated_rejected={} full_build=NOT_RUN "
                "release=NO_GO", count)


if __name__ == "__main__":
    main()
