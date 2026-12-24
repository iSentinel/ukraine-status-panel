#!/usr/bin/env python3
"""Audit RGB flush ordering without claiming physical frame delivery."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def section(source, start, end):
    """Extract one exact production function region."""
    if source.count(start) != 1:
        raise ValueError("Unexpected production section start")
    tail = source.split(start, 1)[1]
    if end not in tail:
        raise ValueError("Missing production section end")
    return tail.split(end, 1)[0]


def executable_lines(source):
    """Ignore single-line source comments when counting callback calls."""
    return "\n".join(line.split("//", 1)[0] for line in source.splitlines())


def check_flush(flush):
    """Enforce deferred ready after successful native DIRECT submit."""
    expected = (
        "!lv_display_flush_is_last(",
        "present_native_frame(",
        "if (!submitted)",
        "last_presented_frame_complete_ = false",
    )
    if any(token not in flush for token in expected):
        raise ValueError("Native DIRECT flush ownership changed")
    if executable_lines(flush).count("lv_display_flush_ready(") != 3:
        raise ValueError("Unexpected number of immediate LVGL releases")
    return True


def check_wait(wait):
    """Do not equate renderer release with hardware frame confirmation."""
    required = (
        "wait_native_frame_complete()",
        "wait_native_frame_complete(20)",
        "recover_native_frame_sync()",
        "last_presented_frame_complete_ = late_complete",
    )
    if any(token not in wait for token in required):
        raise ValueError("Frame wait/recovery policy changed")
    if wait.count("lv_display_flush_ready(") != 2:
        raise ValueError("Unknown final LVGL release path")
    if wait.index("recover_native_frame_sync()") > wait.rindex(
            "lv_display_flush_ready("):
        raise ValueError("LVGL released before recovery attempted")
    return True


def check_rgb(rgb):
    """Require draining stale completion before submitting a new frame."""
    segment = section(rgb, "bool MipiRgb::present_native_frame(",
                      "bool MipiRgb::")
    if segment.count("xSemaphoreTake(") != 1:
        raise ValueError("Stale completion drain missing")
    if "this->frame_done_sem_,\n      0" not in segment:
        raise ValueError("Completion semaphore must drain without waiting")
    if segment.index("xSemaphoreTake(") > segment.index(
            "esp_lcd_panel_draw_bitmap("):
        raise ValueError("Completion drained after draw instead of before")
    return True


def mutation_cases(flush, wait, rgb):
    """Confirm that three unsafe synthetic source changes are rejected."""
    variants = (
        (check_flush, flush.replace("if (!submitted)", "if (submitted)")),
        (check_wait, wait.replace("wait_native_frame_complete(20)",
                                  "wait_native_frame_complete(0)")),
        (check_rgb, rgb.replace(
            "this->frame_done_sem_,\n      0",
            "this->frame_done_sem_,\n      100")),
    )
    for check, changed in variants:
        try:
            check(changed)
        except ValueError:
            continue
        raise AssertionError("Unsafe source mutation was not rejected")


def main():
    """Inspect actual source files without triggering hardware actions."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    lvgl = (ROOT / "components/lvgl/lvgl_esphome.cpp").read_text()
    rgb = (ROOT / "components/mipi_rgb/mipi_rgb.cpp").read_text()
    flush = section(lvgl, "void LvglComponent::flush_cb_(",
                    "bool LvglComponent::qa_capture_native_frame()")
    wait = section(lvgl, "lv_display_set_flush_wait_cb(",
                   "lv_display_add_event_cb(")
    check_flush(flush)
    check_wait(wait)
    check_rgb(rgb)
    mutation_cases(flush, wait, rgb)
    logger.info(
        "LCD_FLUSH_PATH_EVIDENCE=PASS mutations=3 "
        "ready_is_not_hardware_confirmation=True physical_flicker=UNKNOWN")


if __name__ == "__main__":
    main()
