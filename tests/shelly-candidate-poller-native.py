#!/usr/bin/env python3
"""Compile and exercise the future-only Shelly HTTP polling adapter."""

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
TEST = ROOT / "tests/shelly-candidate-poller-native.cpp"


def main():
    """Test a fake HTTP transport under UBSan, without network access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson or compiler unavailable")
    with TemporaryDirectory(prefix="usp-shelly-poller-") as folder:
        binary = Path(folder) / "candidate-poller"
        cmd = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
               "-fsanitize=undefined", "-fno-sanitize-recover=all",
               "-I", str(INCLUDE), "-I", str(STAGE),
               str(TEST), "-o", str(binary)]
        subprocess.run(cmd, check=True, timeout=90)
        subprocess.run([str(binary)], check=True, timeout=30)
    logger.info("SHELLY_CANDIDATE_POLLER_NATIVE=PASS fake http no device")


if __name__ == "__main__":
    main()
