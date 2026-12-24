#!/usr/bin/env python3
"""Compile staged Shelly ESP-IDF transport against a host HTTP test double."""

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
STUB = ROOT / "tests/fixtures/shelly-idf-http-stub"
SOURCE = ROOT / "tests/shelly-idf-transport-stage-native.cpp"


def main():
    """Exercise GET, digest, cleanup, size limits, and offline behavior."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson or g++ unavailable")
    with TemporaryDirectory(prefix="usp-shelly-idf-") as folder:
        binary = Path(folder) / "staged-idf-test"
        command = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                   "-fsanitize=undefined", "-fno-sanitize-recover=all",
                   "-I", str(STUB), "-I", str(INCLUDE), "-I", str(STAGE),
                   str(SOURCE), "-o", str(binary)]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(binary)], check=True, timeout=30)
    logger.info("SHELLY_IDF_TRANSPORT_NATIVE=PASS host stub no hardware")


if __name__ == "__main__":
    main()
