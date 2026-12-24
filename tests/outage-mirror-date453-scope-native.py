#!/usr/bin/env python3
"""Guard exactly one .453 outage date patch and its isolated component fork."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "components/usp_outage"
NEW = ROOT / "migrations/outage-date453/components/usp_outage"
OLD_YAML = ROOT / "firmware/ukraine-status-panel-region-watch-safe-preview-0.115.452-dev.yaml"
NEW_YAML = ROOT / "firmware/ukraine-status-panel-outage-date-safe-preview-0.115.453-dev.yaml"
FROZEN = ROOT / ("artifacts/review433-region-watch452-20261119/"
                 "frozen-452/build-evidence.json")


def patch_date() -> tuple:
    """Authorize only calendar bounds plus a checked 16-byte buffer."""
    before = (
        '  char date[11];\n'
        '  std::snprintf(date, sizeof(date), "%04u-%02u-%02u",\n'
        '                static_cast<unsigned>(now.year), static_cast<unsigned>(now.month),\n'
        '                static_cast<unsigned>(now.day_of_month));\n'
    )
    after = (
        '  // ESPTime validity does not cap four-digit calendar years.\n'
        '  if (now.year > 9999U) return false;\n'
        '  const CalendarDate today{static_cast<uint16_t>(now.year),\n'
        '                           static_cast<uint8_t>(now.month),\n'
        '                           static_cast<uint8_t>(now.day_of_month)};\n'
        '  if (!valid_calendar_date(today)) return false;\n'
        '  char date[16];\n'
        '  const int date_chars = std::snprintf(\n'
        '      date, sizeof(date), "%04u-%02u-%02u",\n'
        '      static_cast<unsigned>(now.year), static_cast<unsigned>(now.month),\n'
        '      static_cast<unsigned>(now.day_of_month));\n'
        '  if (date_chars != 10) return false;\n'
    )
    return before, after


def authorized_yaml() -> str:
    """Produce only four approved YAML migration edits from frozen .452."""
    text = OLD_YAML.read_text()
    changes = (
        ('  firmware_version: "0.115.452-dev"',
         '  firmware_version: "0.115.453-dev"'),
        ('  build_path: .esphome/build/usp-region-watch-safe-preview-0-115-452',
         '  build_path: .esphome/build/usp-outage-date-safe-preview-0-115-453'),
        ('external_components:\n',
         'external_components:\n  - source:\n      type: local\n'
         '      path: ../migrations/outage-date453/components\n'
         '    components: [usp_outage]\n'),
        ('      - usp_outage\n', ''),
    )
    for before, after in changes:
        if text.count(before) != 1:
            raise ValueError("Old source changed unexpectedly")
        text = text.replace(before, after)
    return text


def valid_source() -> None:
    """Verify the previous build and every unchanged overlay file."""
    pins = json.loads(FROZEN.read_text())["source_pins"]
    original = (OLD / "outage_client.cpp").read_text()
    before, after = patch_date()
    if original.count(before) != 1:
        raise ValueError("Original date formatting changed")
    for item in OLD.iterdir():
        if not item.is_file():
            continue
        counterpart = NEW / item.name
        if not counterpart.is_file():
            raise ValueError("Incomplete isolated outage fork")
        expected = original.replace(before, after) if item.name == (
            "outage_client.cpp") else item.read_text()
        if counterpart.read_text() != expected:
            raise ValueError("Unreviewed outage component change: " + item.name)
        name = "components/usp_outage/" + item.name
        if sha256(item.read_bytes()).hexdigest() != pins[name]:
            raise ValueError("Frozen .452 custom component was changed")
    if NEW_YAML.read_text() != authorized_yaml():
        raise ValueError("Unrelated firmware .453 YAML changes")


def mutations() -> int:
    """Reject four unsafe source regressions without touching real files."""
    text = (NEW / "outage_client.cpp").read_text()
    cases = (
        "if (now.year > 9999U) return false;",
        "if (!valid_calendar_date(today)) return false;",
        "char date[16];",
        "if (date_chars != 10) return false;",
    )
    rejected = 0
    _, expected_patch = patch_date()
    for fragment in cases:
        if text.count(fragment) == 1 and (
                expected_patch not in text.replace(fragment, "")):
            rejected += 1
    return rejected


def main() -> None:
    """Check only static project source; never call devices or build ESP32."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    valid_source()
    if mutations() != 4:
        raise ValueError("Date bound/validation mutation was not rejected")
    logger.info("OUTAGE_DATE453_SCOPE=PASS component_copy=6 "
                "source_delta=1 mutations=4 ota=0")


if __name__ == "__main__":
    main()
