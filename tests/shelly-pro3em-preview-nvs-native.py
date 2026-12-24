#!/usr/bin/env python3
"""Check fail-closed owner migration of retired EM-50 ESP32 NVS fields."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel-pro3em-preview-0.115.444-dev.yaml"
EXPECTED = (
    ("web_shelly_host", "restore_value: false"),
    ("web_shelly_port", "restore_value: false"),
    ("web_shelly_password", "restore_value: false"),
    ("web_shelly_mains_channel", "restore_value: false"),
    ("web_shelly_enabled", "restore_mode: ALWAYS_OFF"),
    ("shelly_mains_channel", "restore_value: no"),
)


def section(text: str, name: str) -> str:
    """Read only the named YAML object's own field block."""
    global_item = name == "shelly_mains_channel"
    marker = ("  - id: " if global_item else "    id: ") + name + "\n"
    if text.count(marker) != 1:
        raise ValueError(f"Invalid YAML ID count: {name}")
    start = text.index(marker)
    separator = "\n  - id:" if global_item else "\n  - platform:"
    end = text.find(separator, start)
    return text[start:end if end >= 0 else len(text)]


def verify(text: str) -> None:
    """Reject any reboot path that restores obsolete Shelly settings."""
    for name, marker in EXPECTED:
        block = section(text, name)
        if marker not in block:
            raise ValueError(f"Retired NVS field restored: {name}")
    if 'initial_value: "192.0.2.176"' not in section(
            text, "web_shelly_host"):
        raise ValueError("New Shelly endpoint missing")
    if 'initial_option: "L1"' not in section(
            text, "web_shelly_mains_channel"):
        raise ValueError("Safe phase default missing")
    if 'initial_value: 80' not in section(text, "web_shelly_port"):
        raise ValueError("Safe port default missing")
    if "id(web_shelly_enabled).state" not in text:
        raise ValueError("No boot enable guard")
    if 'initial_value: "192.0.2.179"' in text:
        raise ValueError("Retired EM-50 endpoint still in preview")


def negative_tests(text: str) -> int:
    """Prove mutations of each retained field are detected."""
    for name, marker in EXPECTED:
        block = section(text, name)
        modified = block.replace(marker, "restore_value: true")
        if modified == block:
            raise AssertionError("No test mutation")
        try:
            verify(text.replace(block, modified, 1))
        except ValueError:
            continue
        raise AssertionError(f"Unsafe NVS mutation accepted: {name}")
    return len(EXPECTED)


def main() -> None:
    """Validate only the isolated future preview, never the installed panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    text = YAML.read_text()
    verify(text)
    count = negative_tests(text)
    logger.info("SHELLY_PRO3EM_PREVIEW_NVS=PASS safeguards={} "
                "negatives={} ota=0", len(EXPECTED), count)


if __name__ == "__main__":
    main()
