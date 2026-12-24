#!/usr/bin/env python3
"""Test future-only Shelly LCD/Web bridge with production presentation."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
JSON_INCLUDE = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
                "managed_components/bblanchon__arduinojson/src")
SHELLY_INCLUDE = ROOT / "prototypes/shelly-multimodel"
DISPLAY_INCLUDE = ROOT / "firmware/include"
TEST = ROOT / "tests/shelly-presentation-stage-native.cpp"


def main():
    """Check real text formatting, stale clearing and model labelling."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (JSON_INCLUDE / "ArduinoJson.h").exists():
        raise RuntimeError("Native compiler or pinned ArduinoJson unavailable")
    with TemporaryDirectory(prefix="usp-shelly-presentation-") as directory:
        target = Path(directory) / "shelly-presentation"
        cmd = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
               "-fsanitize=undefined", "-fno-sanitize-recover=all",
               "-I", str(JSON_INCLUDE), "-I", str(SHELLY_INCLUDE),
               "-I", str(DISPLAY_INCLUDE), str(TEST), "-o", str(target)]
        subprocess.run(cmd, check=True, timeout=90)
        subprocess.run([str(target)], check=True, timeout=30)
    logger.info("SHELLY_PRESENTATION_STAGE_NATIVE=PASS no device")


if __name__ == "__main__":
    main()
