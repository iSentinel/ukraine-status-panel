#!/usr/bin/env python3
"""Keep the old resident Home cache available only as unreachable helper code."""
from pathlib import Path
from firmware_version_guard import CURRENT_FIRMWARE_MARKER

ROOT = Path(__file__).resolve().parents[1]
CPP = (ROOT / "components/lvgl/lvgl_esphome.cpp").read_text()
HDR = (ROOT / "components/lvgl/lvgl_esphome.h").read_text()
RGB = (ROOT / "components/mipi_rgb/mipi_rgb.cpp").read_text()
PROFILES = (
    ROOT / "firmware/ukraine-status-panel.yaml",
    ROOT / "firmware/ukraine-status-panel-production.yaml",
    ROOT / "firmware/ukraine-status-panel-public-first-flash.yaml",
)


def need(condition, message):
    """Fail with one readable contract message."""
    if not condition:
        raise SystemExit("FAIL: " + message)


for path in PROFILES:
    text = path.read_text()
    need(CURRENT_FIRMWARE_MARKER in text, f"{path.name} version")
    need("- id: schedule_home_native_frame_cache" in text,
         f"{path.name} dormant helper missing")
    need("- id: show_home_fast" in text, f"{path.name} Home route missing")
    need("script.execute: schedule_home_native_frame_cache" not in text,
         f"{path.name} runtime cache schedule returned")
    need("id(schedule_home_native_frame_cache).execute()" not in text,
         f"{path.name} direct cache schedule returned")
    need("present_home_native_frame_cache()" not in text,
         f"{path.name} runtime native presentation returned")
    need("HOME_FAST_NAV first_paint=LVGL cache=DISABLED" in text,
         f"{path.name} ordinary LVGL fallback marker missing")
    need(text.count("script.execute: show_home_fast") >= 6,
         f"{path.name} Home return routing changed")

need("config.num_fbs = 3;" in RGB, "RGB topology changed")
need("refresh_home_native_frame_cache" in HDR and
     "present_home_native_frame_cache" in HDR,
     "isolated helper API unexpectedly removed")
refresh = CPP.split("bool LvglComponent::refresh_home_native_frame_cache() {", 1)[1]
refresh = refresh.split("bool LvglComponent::present_home_native_frame_cache()", 1)[0]
need("std::memcpy(buf3, this->last_presented_frame_, frame_bytes)" in refresh,
     "isolated helper copy implementation changed")
print("HOME_FAST_FIRST_PAINT_STATIC=PASS runtime_disabled helper_retained pclk_topology_unchanged")
