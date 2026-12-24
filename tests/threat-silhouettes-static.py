#!/usr/bin/env python3
"""Guard offline LVGL silhouette bindings, palette and position semantics."""

import argparse
from pathlib import Path

from loguru import logger

ROOT = Path.cwd()
KINDS = ("uav", "fpv", "recon", "missile",
         "ballistic", "kab", "mig31k", "unknown")


def check_assets(text):
    """Require a full source-backed binary asset declaration per class."""
    for kind in KINDS:
        assert text.count(f"id: threat_icon_{kind}_24") == 1
        assert f"threat-{kind}-24.png" in text
    assert text.count("type: BINARY") >= len(KINDS)


def check_overlays(text):
    """Ensure each image is a noninteractive, initially hidden overlay."""
    for index in range(12):
        token = f"id: fullscreen_threat_glyph_{index}\n"
        assert text.count(token) == 1
        block = text.split(token, 1)[1].split("\n                - ", 1)[0]
        for required in ("hidden: true", "clickable: false",
                         "scrollable: false", "image_recolor_opa: cover"):
            assert required in block, (index, required)


def check_refresh(text):
    """Reject invented coordinates, extra trails and unconditional redraws."""
    start = text.index("  - id: refresh_fullscreen_threat_icons\n")
    end = text.index("\n  - id: refresh_neptun_ui", start)
    code = text[start:end]
    required = ("marker_cache.update(current.data(), used)",
                "glyph_sources[glyph_kind]",
                "lv_image_set_src(glyph,",
                "lv_image_set_rotation(glyph,",
                "marker.heading >= 0 ? marker.heading * 10 : 0",
                "lv_obj_set_style_image_recolor(",
                "lv_obj_set_style_outline_width(",
                "usp_lcd_navigation::hidden(glyph, true)",
                "snapshot.threat_points.data()",
                "threat_fullscreen_point(",
                "Operation::NONE")
    for token in required:
        assert token in code, token
    assert "extrapolat" not in code.lower() and "trail_" not in code.lower()
    assert code.count("lv_image_set_src(glyph,") == 1


def main():
    """Verify source without flashing or creating firmware binaries."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=
                        Path(__file__).resolve().parents[1] /
                        "firmware/ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml")
    args = parser.parse_args()
    text = args.config.read_text()
    check_assets(text)
    check_overlays(text)
    check_refresh(text)
    logger.info("R43311_SILHOUETTES_STATIC=PASS kinds=8 slots=12 "
                "heading_truth=1 palette=1 approximate_outline=1")


if __name__ == "__main__":
    main()
