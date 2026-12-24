#!/usr/bin/env python3
"""Validate source-only Shelly Web controls against native C++ policy."""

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
TEST = ROOT / "tests/shelly-ui-stage-native.cpp"


def main():
    """Compile isolated UI-to-request policy under UBSan."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Missing pinned ArduinoJson or g++")
    with TemporaryDirectory(prefix="usp-shelly-ui-") as directory:
        binary = Path(directory) / "shelly-ui-test"
        command = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(INCLUDE), "-I", str(STAGE), str(TEST),
            "-o", str(binary),
        ]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(binary)], check=True, timeout=30)
    logger.info("SHELLY_UI_STAGE_NATIVE=PASS source only")


if __name__ == "__main__":
    main()
