#!/usr/bin/env python3
"""Validate future-only bounded C++ LCD snapshot model with host UBSan."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("lcd-task-snapshot-header-native.cpp",
     "FUTURE_LVGL_TASK_SNAPSHOT_HEADER_HOST=PASS"),
    ("lcd-task-snapshot-header-stress-native.cpp",
     "RANDOMIZED_PAGE_REQUESTS=PASS cases=100000 changes=80537"),
)


def run_case(name, marker, directory):
    """Build a strict host executable and require its acceptance marker."""
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("g++ compiler is required")
    binary = Path(directory) / "lcd-task-snapshot-test"
    command = [compiler, "-std=c++17", "-O1", "-Wall", "-Wextra",
               "-Werror", "-pedantic", "-fsanitize=undefined",
               "-fno-sanitize-recover=all", "-I", str(ROOT / "include"),
               str(ROOT / "tests" / name), "-o", str(binary)]
    subprocess.run(command, check=True, capture_output=True,
                   text=True, timeout=90)
    result = subprocess.run([str(binary)], check=True,
                            capture_output=True, text=True, timeout=30)
    if marker not in result.stdout:
        raise AssertionError(f"Missing acceptance marker: {name}")
    if name.endswith("-stress-native.cpp"):
        if "BOUNDARY_PAGE_REQUESTS=PASS tests=2" not in result.stdout:
            raise AssertionError("Saturation checks missing")


def main():
    """Run host validation only; no ESP32 firmware build or OTA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-lcd-header-native-") as folder:
        for name, marker in CASES:
            run_case(name, marker, folder)
    logger.info("LCD_TASK_SNAPSHOT_HEADER_NATIVE=PASS cases={} host_only=True",
                len(CASES))


if __name__ == "__main__":
    main()
