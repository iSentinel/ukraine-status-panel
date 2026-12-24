#!/usr/bin/env python3
"""Verify task-side RGB health sensors do not affect ISR or display timing."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "components/lvgl/lvgl_esphome.h"
SOURCE = ROOT / "components/lvgl/lvgl_esphome.cpp"
FIRMWARE = ROOT / "firmware/ukraine-status-panel.yaml"
RGB = ROOT / "components/mipi_rgb/mipi_rgb.cpp"


def sensor_block(text, entity):
    """Return one diagnostic YAML block without mixing sensor entities."""
    marker = "    id: " + entity + "\n"
    assert text.count(marker) == 1
    section = text[text.index(marker):]
    return section.split("\n  - platform:", 1)[0]


def verify_task_counters():
    """Require existing counters to be exported without ISR writes."""
    header = HEADER.read_text()
    cpp = SOURCE.read_text()
    rgb = RGB.read_text()
    assert "get_rgb_late_frame_confirmations() const" in header
    assert "get_rgb_hard_restart_attempts() const" in header
    assert "return this->frame_late_recoveries_;" in header
    assert "return this->frame_hard_restarts_;" in header
    assert "++self->frame_late_recoveries_;" in cpp
    assert "++self->frame_hard_restarts_;" in cpp
    assert "wait_native_frame_complete(20)" in cpp
    assert "recover_native_frame_sync()" in cpp
    isr = rgb.split("IRAM_ATTR bool MipiRgb::on_frame_complete_", 1)[1]
    isr = isr.split("bool MipiRgb::wait_for_frame_complete_", 1)[0]
    assert "xSemaphoreGiveFromISR" in isr
    assert "frame_late_recoveries_" not in isr
    assert "frame_hard_restarts_" not in isr


def verify_sensors():
    """Keep diagnostic entities noninteractive and sampled at 10 seconds."""
    yaml = FIRMWARE.read_text()
    assert "# WEB_RUNTIME_BEGIN: rgb-task-native-only" in yaml
    assert "# WEB_RUNTIME_END: rgb-task-native-only" in yaml
    public = (ROOT / "firmware/ukraine-status-panel-public-first-flash.yaml").read_text()
    assert "lcd_rgb_late_frame_confirmations" not in public
    assert "lcd_rgb_hard_restart_attempts" not in public
    assert "lcd_logical_page_index" not in public
    names = (
        ("lcd_rgb_late_frame_confirmations",
         "get_rgb_late_frame_confirmations()"),
        ("lcd_rgb_hard_restart_attempts",
         "get_rgb_hard_restart_attempts()"),
        ("lcd_logical_page_index", "get_current_page()"),
    )
    for entity, accessor in names:
        block = sensor_block(yaml, entity)
        assert "entity_category: diagnostic" in block
        assert "update_interval: 10s" in block
        assert "accuracy_decimals: 0" in block
        assert "id(panel_lvgl)." + accessor in block
        assert "button.press" not in block
        assert "script.execute" not in block
    assert yaml.count("RGB Hard Restart Attempts") == 1
    assert yaml.count("RGB Late Frame Confirmations") == 1


def main():
    """Verify source-only contract without contacting ESP32 hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify_task_counters()
    verify_sensors()
    logger.info("LVGL_RGB_NATIVE_DIAGNOSTICS=PASS sensors=3 "
                "task_side_only=True firmware_builds=0")


if __name__ == "__main__":
    main()
