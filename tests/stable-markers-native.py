#!/usr/bin/env python3
"""Check stable LVGL threat marker rendering without device or OTA access."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path.cwd() if Path("firmware").is_dir() else Path(__file__).resolve().parents[1]


def source_checks(source: Path) -> None:
    """Require identity-based state cache and no unconditional hides."""
    text = source.read_text()
    assert text.count("usp_stable_threat_markers::Cache marker_cache") == 1
    assert text.count("marker_cache.update(current.data(), used)") == 1
    assert "Operation::NONE" in text
    assert "Operation::HIDE" in text
    assert text.count('lv_obj_add_flag(markers[index], LV_OBJ_FLAG_HIDDEN);') == 0
    assert "usp_fullscreen_region_watch::Tracker watcher" in text
    assert text.count("    - include/usp_stable_threat_markers.h") == 1
    logger.info("R43307_STAGED_LVGL=PASS no_unconditional_hide stable_id_slots")


def main() -> None:
    """Run native sanitizer checks against exact candidate header and LVGL."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--header", type=Path)
    parser.add_argument("--fixture", type=Path)
    args = parser.parse_args()
    source_checks(args.source or ROOT /
                  "firmware/ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml")
    header = args.header or ROOT / "include/usp_stable_threat_markers.h"
    fixture = args.fixture or ROOT / "tests/stable-threat-markers-native.cpp"
    with TemporaryDirectory(prefix="usp-stable-threat-markers-") as folder:
        binary = Path(folder) / "native"
        command = [
            shutil.which("g++") or "g++", "-std=c++17",
            "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", "-I", str(header.parent),
            str(fixture), "-o", str(binary),
        ]
        subprocess.run(command, check=True)
        result = subprocess.run([str(binary)], text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stderr + result.stdout)
        logger.info("{}", result.stdout.strip())


if __name__ == "__main__":
    main()
