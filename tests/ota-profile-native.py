#!/usr/bin/env python3
"""Exercise real OTA profile parsing without signing or device access."""

import argparse
import sys
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from ota_release_contract import ensure_private_profile


def rejected(text):
    """Require malformed or diagnostic profiles to fail."""
    try:
        ensure_private_profile(Path("candidate.yaml"), text)
    except RuntimeError:
        return
    raise AssertionError("Invalid profile accepted")


def check_negative_cases(text):
    """Cover the review regressions and ambiguous configuration input."""
    cases = [
        "# enable_ota_rollback: true\n# safe_mode:\n"
        "# ota: false\n# web_server_password\n",
        text.replace(
            "enable_ota_rollback: true", "enable_ota_rollback: false"
        ),
        text.replace(
            "enable_ota_rollback: true", 'enable_ota_rollback: "true"'
        ),
        text.replace("  ota: false", "  ota: true"),
        text.replace("safe_mode:\n", "safe_mode:\n  disabled: true\n"),
        text.replace("api:\n", "api:\n  actions: []\n"),
        text.replace("api:\n", "api:\n  services: []\n"),
        text + "\npackages:\n  base: !include other.yaml\n",
        text + "\nweb_server: {}\n",
        text.replace("  auth:\n", "  missing_auth:\n"),
        text.replace("  encryption:\n", "  missing_encryption:\n"),
        "web_server: [unterminated",
    ]
    for candidate in cases:
        assert candidate != text
        rejected(candidate)
    return len(cases)


def check_ota_encryption_cases(text):
    """Reject missing, plaintext, duplicate, or non-ESPHome OTA transports."""
    block = "ota:\\n  - platform: esphome\\n    encryption: {}\\n".replace("\\n", "\n")
    if text.count(block) != 1:
        raise AssertionError("Expected exactly one encrypted OTA entry")
    changes = (
        "",
        "ota:\n  platform: esphome\n  encryption: {}\n",
        "ota:\n  - platform: web_server\n    encryption: {}\n",
        "ota:\n  - platform: esphome\n",
        "ota:\n  - platform: esphome\n    encryption: false\n",
        "ota:\n  - platform: esphome\n    encryption: null\n",
        "ota:\n  - platform: esphome\n    encryption: {key: mismatch}\n",
        "ota:\n  - platform: esphome\n    password: legacy\n",
        block + "  - platform: esphome\n    encryption: {}\n",
        "ota:\n  - platform: esphome\n    encryption: {}\n    password: legacy\n",
        "ota:\n  - platform: esphome\n    encryption: {}\n    platform: esphome\n",
        "ota:\n  - platform: esphome\n    encryption: []\n",
    )
    for replacement in changes:
        rejected(text.replace(block, replacement))
    return len(changes)


def main():
    """Validate real production and engineering files, then negative cases."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    path = ROOT / "firmware/ukraine-status-panel-production.yaml"
    text = path.read_text()
    ensure_private_profile(path, text)
    rejected((ROOT / "firmware/ukraine-status-panel.yaml").read_text())
    count = check_negative_cases(text) + check_ota_encryption_cases(text)
    logger.info("OTA_PROFILE_NATIVE=PASS negative={} production=1", count + 1)


if __name__ == "__main__":
    main()
