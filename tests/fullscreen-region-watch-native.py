#!/usr/bin/env python3
"""Verify fullscreen region watch against source map masks and Neptun IDs."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path.cwd() if Path("components/usp_neptun").is_dir() else Path(__file__).resolve().parents[1]


def verify_map_bindings(config):
    """Require exact alignment with the existing 25-region touch hit test."""
    source = config.read_text()
    pattern = r"static const usp_map_touch::RegionMask regions\[\] = \{\n(.*?)\n          \};"
    tables = re.findall(pattern, source, re.DOTALL)
    if len(tables) != 2 or tables[0] != tables[1]:
        raise RuntimeError("Fullscreen watch masks differ from touch selection")
    if tables[0].count("id(alert_region_ua_") != 25:
        raise RuntimeError("Region mask inventory is incomplete")
    required = (
        "id: fullscreen_map_touch_surface",
        "id: select_region_from_map_point",
        "id: fullscreen_region_watch_label",
        "id: fullscreen_region_watch_pin",
        "usp_fullscreen_region_watch::Tracker watcher",
        "usp_xtensa_literals:",
        "- usp_xtensa_literals",
        "snapshot.threat_points.data()",
        "snapshot.sequence, selected, fresh, locate",
        "id(schedule_fullscreen_threat_icons_refresh).execute()",
        "id(alert_region_ua_32_mask), 259, 95",
        "slot.border = locate(point) == selected ? usp_ui_design_tokens::WATCH_BORDER : slot.semantic;",
        "usp_lcd_navigation::label_text(",
    )
    missing = [entry for entry in required if entry not in source]
    if missing:
        raise RuntimeError(f"Fullscreen region watch bindings missing: {missing}")
    logger.info("REGION_WATCH_MASKS=PASS masks=25 taps=1 kyiv_city=1")


def run_native(header, fixture):
    """Compile actual tracker with ASan/UBSan and run ID transition cases."""
    with TemporaryDirectory(prefix="usp-fullscreen-region-watch-") as tmp:
        binary = Path(tmp) / "region-watch-native"
        command = [
            shutil.which("g++") or "g++",
            "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(header.parent),
            "-I", str(ROOT / "components/usp_neptun"),
            str(fixture), "-o", str(binary),
        ]
        subprocess.run(command, check=True)
        run = subprocess.run([str(binary)], text=True, capture_output=True)
        if run.returncode:
            raise RuntimeError(run.stdout + run.stderr)
        logger.info("{}", run.stdout.strip())


def main():
    """Run offline source contract, no build, device calls, or OTA."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--header", type=Path)
    parser.add_argument("--fixture", type=Path)
    args = parser.parse_args()
    header = args.header or ROOT / "include/usp_fullscreen_region_watch.h"
    config = args.config or ROOT / (
        "firmware/ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml"
    )
    fixture = args.fixture or ROOT / "tests/fullscreen-region-watch-native.cpp"
    verify_map_bindings(config)
    run_native(header, fixture)


if __name__ == "__main__":
    main()
