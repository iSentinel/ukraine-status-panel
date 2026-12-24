#!/usr/bin/env python3
"""Compile source-only Shelly C++ parser using pinned ArduinoJson v7."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
JSON_INCLUDE = (
    ROOT / "firmware/.esphome/build/ukraine-status-panel/"
    "managed_components/bblanchon__arduinojson/src"
)
HEADER = ROOT / "prototypes/shelly-multimodel/shelly_rpc_stage.h"
TEST = ROOT / "tests/shelly-rpc-stage-native.cpp"
RECORDED = ROOT / "tests/fixtures/shelly-em50-recorded-status-20261106.json"


def main():
    """Build/test isolated C++ with warnings as errors and UBSan."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    compiler = shutil.which("g++")
    if compiler is None or not (JSON_INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Required compiler or pinned ArduinoJson unavailable")
    if not HEADER.is_file() or not TEST.is_file() or not RECORDED.is_file():
        raise RuntimeError("Staged source and native test must both exist")
    with TemporaryDirectory(prefix="usp-shelly-stage-") as directory:
        executable = Path(directory) / "shelly-stage-test"
        command = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(JSON_INCLUDE), "-I", str(HEADER.parent),
            str(TEST), "-o", str(executable),
        ]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(executable), str(RECORDED)], check=True, timeout=30)
    logger.info("SHELLY_CPP_STAGE_NATIVE=PASS UBSan no firmware build")


if __name__ == "__main__":
    main()
