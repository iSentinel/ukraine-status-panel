#!/usr/bin/env python3
"""Compile source-only Shelly persisted-settings migration policy."""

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
TEST = ROOT / "tests/shelly-migration-stage-native.cpp"


def main():
    """Test no-reset migration behavior with the native C++ toolchain."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if compiler is None or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Native compiler or pinned ArduinoJson unavailable")
    with TemporaryDirectory(prefix="usp-shelly-migration-") as directory:
        target = Path(directory) / "migration-test"
        command = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(INCLUDE), "-I", str(STAGE), str(TEST),
            "-o", str(target),
        ]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(target)], check=True, timeout=30)
    logger.info("SHELLY_MIGRATION_STAGE_NATIVE=PASS source only")


if __name__ == "__main__":
    main()
