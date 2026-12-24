#!/usr/bin/env python3
"""Derive source-only .454 without diagnostic API actions from frozen .453."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ota_release_contract import ensure_private_profile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ("firmware/ukraine-status-panel-outage-date-safe-"
                 "preview-0.115.453-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-outage-date-"
                 "production-preview-0.115.454-dev.yaml")
SOURCE_PIN = "5e5549da403c75b5c53b53badec149920e53729c45a57a6178242a025f95d329"


def replace_exact(text: str, old: str, new: str) -> str:
    """Refuse ambiguous source anchors before writing output."""
    if text.count(old) != 1:
        raise ValueError("Expected a single original .453 version/build field")
    return text.replace(old, new)


def derived(text: str) -> str:
    """Remove only 93 API action definitions, keep secure OTA settings."""
    if sha256(text.encode()).hexdigest() != SOURCE_PIN:
        raise ValueError("Unexpected .453 preview source bytes")
    start = text.index("\n  actions:\n", text.index("\napi:\n"))
    end = text.index("\nsafe_mode:\n", start)
    comments = text.rfind("\n# Keep the OTA rollback", start, end)
    if comments != -1:
        end = comments
    if text[start:end].count("    - action:") != 93:
        raise ValueError("Diagnostic API action inventory changed")
    result = text[:start] + text[end:]
    result = replace_exact(
        result, '  firmware_version: "0.115.453-dev"',
        '  firmware_version: "0.115.454-dev"')
    result = replace_exact(
        result, '  build_path: .esphome/build/usp-outage-date-safe-preview-0-115-453',
        '  build_path: .esphome/build/usp-outage-date-production-preview-0-115-454')
    ensure_private_profile(TARGET, result)
    if "\n  actions:\n" in result or "    - action:" in result:
        raise ValueError("Diagnostic API action still present")
    return result


def main() -> None:
    """Write only one new source-only production preview, no compile or OTA."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    if args.output.resolve() != TARGET:
        parser.error("Only the exact .454 production preview path is supported")
    if TARGET.exists():
        parser.error("Target already exists; never overwrite source")
    result = derived(SOURCE.read_text())
    with os.fdopen(os.open(TARGET, os.O_WRONLY | os.O_CREAT |
                          os.O_EXCL, 0o600), "w") as file:
        file.write(result)
    logger.info("R43309_SOURCE454=DERIVED_NO_OTA"
                " diagnostic_actions_removed=93 sha256={}",
                sha256(TARGET.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
