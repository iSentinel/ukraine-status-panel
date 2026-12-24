#!/usr/bin/env python3
"""Validate staged Shelly worker/LVGL shared snapshot and epoch fencing."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ARDUINO = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
           "managed_components/bblanchon__arduinojson/src")
STAGE = ROOT / "prototypes/shelly-multimodel"
INCLUDE = ROOT / "firmware/include"
SOURCE = ROOT / "tests/shelly-shared-snapshot-native.cpp"


def main():
    """Exercise two concurrent tasks under UBSan without device access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (ARDUINO / "ArduinoJson.h").exists():
        raise RuntimeError("Missing g++ or pinned ArduinoJson")
    with TemporaryDirectory(prefix="usp-shelly-shared-") as folder:
        binary = Path(folder) / "shared-bridge"
        args = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                "-pthread", "-fsanitize=undefined",
                "-fno-sanitize-recover=all",
                "-I", str(ARDUINO), "-I", str(STAGE), "-I", str(INCLUDE),
                str(SOURCE), "-o", str(binary)]
        subprocess.run(args, check=True, timeout=90)
        subprocess.run([str(binary)], check=True, timeout=30)
    logger.info("SHELLY_SHARED_SNAPSHOT_NATIVE=PASS no ESP32 device")


if __name__ == "__main__":
    main()
