#!/usr/bin/env python3
"""Compile and test source-only Shelly routing and freshness contracts."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
           "managed_components/bblanchon__arduinojson/src")
STAGE = ROOT / "prototypes/shelly-multimodel"
SOURCE = ROOT / "tests/shelly-profile-stage-native.cpp"


def main():
    """Validate selected RPC paths with the project's ArduinoJson v7."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson or compiler is missing")
    with TemporaryDirectory(prefix="usp-shelly-routing-") as directory:
        binary = Path(directory) / "profile-stage"
        command = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(INCLUDE), "-I", str(STAGE), str(SOURCE),
            "-o", str(binary),
        ]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(binary)], check=True, timeout=30)
    logger.info("SHELLY_ROUTING_STAGE_NATIVE=PASS no ESP32 firmware build")


if __name__ == "__main__":
    main()
