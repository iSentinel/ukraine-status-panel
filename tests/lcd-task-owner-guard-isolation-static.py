#!/usr/bin/env python3
"""Prevent future LVGL task-owner guard from being wired into production."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    "components/lvgl/lvgl_esphome.cpp",
    "components/lvgl/lvgl_esphome_host.cpp",
    "components/lvgl/lvgl_esphome.h",
    "firmware/ukraine-status-panel.yaml",
    "firmware/ukraine-status-panel-production.yaml",
)


def main():
    """Reject premature production header inclusion or guard references."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    for name in SOURCES:
        source = (ROOT / name).read_text()
        if ("usp_lcd_task_owner_guard.h" in source
                or "LcdGuardedPagePublisher" in source):
            raise AssertionError(f"Task owner guard wired early: {name}")
    header = ROOT / "include/usp_lcd_task_owner_guard.h"
    text = header.read_text()
    if ("xTaskGetCurrentTaskHandle()" not in text
            or "portENTER_CRITICAL" not in text):
        raise AssertionError("Target task identity gate is missing")
    logger.info("LCD_TASK_OWNER_GUARD_ISOLATION=PASS checks={} "
                "production_wiring=False", len(SOURCES))


if __name__ == "__main__":
    main()
