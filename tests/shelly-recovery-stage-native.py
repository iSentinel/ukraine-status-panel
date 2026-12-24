#!/usr/bin/env python3
"""Compile the future-only Shelly offline/recovery voltage state machine."""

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
TEST = ROOT / "tests/shelly-recovery-stage-native.cpp"


def main():
    """Run C++ state tests under UBSan, with no hardware calls."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("g++ or pinned ArduinoJson missing")
    with TemporaryDirectory(prefix="usp-shelly-recovery-") as directory:
        executable = Path(directory) / "recovery-test"
        command = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(INCLUDE), "-I", str(STAGE), str(TEST),
            "-o", str(executable),
        ]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(executable)], check=True, timeout=30)
    logger.info("SHELLY_RECOVERY_STAGE_NATIVE=PASS no device actions")


if __name__ == "__main__":
    main()
