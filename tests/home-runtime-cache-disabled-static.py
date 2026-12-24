#!/usr/bin/env python3
"""Keep the optional full-frame Home resident cache out of normal runtime."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILES = (
    ROOT / "firmware/ukraine-status-panel.yaml",
    ROOT / "firmware/ukraine-status-panel-production.yaml",
    ROOT / "firmware/ukraine-status-panel-public-first-flash.yaml",
)
MIPI = (ROOT / "components/mipi_rgb/mipi_rgb.cpp").read_text()

for path in PROFILES:
    text = path.read_text()
    assert "script.execute: schedule_home_native_frame_cache" not in text, path.name
    assert "id(schedule_home_native_frame_cache).execute()" not in text, path.name
    assert "present_home_native_frame_cache()" not in text, path.name
    assert "pclk_frequency: 20MHz" in text, path.name

assert "constexpr size_t bounce_buffer_lines = 20;" in MIPI
assert "config.num_fbs = 3;" in MIPI
print("HOME_RUNTIME_CACHE_DISABLED_STATIC=PASS no_full_frame_home_copy pclk20 bounce20 rgb_topology_unchanged")
