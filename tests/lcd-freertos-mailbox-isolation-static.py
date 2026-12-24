#!/usr/bin/env python3
"""Reject accidental production wiring of the future LCD mailbox."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION = (
    "components/lvgl/lvgl_esphome.cpp",
    "components/lvgl/lvgl_esphome_host.cpp",
    "components/lvgl/lvgl_esphome.h",
    "firmware/ukraine-status-panel.yaml",
    "firmware/ukraine-status-panel-production.yaml",
)


def main():
    """Check that no production source includes the future-only mailbox."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    include = "usp_lcd_freertos_mailbox.h"
    for filename in PRODUCTION:
        body = (ROOT / filename).read_text()
        if include in body or "LcdSnapshotMailbox" in body:
            raise AssertionError(f"Unexpected mailbox wiring: {filename}")
    header = ROOT / "include/usp_lcd_freertos_mailbox.h"
    body = header.read_text()
    if "portENTER_CRITICAL" not in body or "portEXIT_CRITICAL" not in body:
        raise AssertionError("Target critical-section guard missing")
    if "std::mutex" in body:
        raise AssertionError("Host mutex cannot be used in target header")
    logger.info("LCD_FREERTOS_MAILBOX_ISOLATION=PASS production_files={} "
                "future_only=True", len(PRODUCTION))


if __name__ == "__main__":
    main()
