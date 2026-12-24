#!/usr/bin/env python3
"""Test isolated Shelly model/profile discovery with pinned ArduinoJson."""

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
SOURCE = ROOT / "tests/shelly-identity-stage-native.cpp"
RECORDED = ROOT / "tests/fixtures/shelly-em50-identity-20261106.json"


def main():
    """Compile and validate source-only profile selection under UBSan."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not RECORDED.is_file():
        raise RuntimeError("C++ compiler or sanitized EM50 fixture unavailable")
    with TemporaryDirectory(prefix="usp-shelly-identity-") as directory:
        binary = Path(directory) / "identity-test"
        command = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(INCLUDE), "-I", str(STAGE), str(SOURCE),
            "-o", str(binary),
        ]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(binary), str(RECORDED)],
                       check=True, timeout=30)
    logger.info("SHELLY_IDENTITY_STAGE_NATIVE=PASS no firmware changes")


if __name__ == "__main__":
    main()
