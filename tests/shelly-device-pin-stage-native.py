#!/usr/bin/env python3
"""Test future-only Shelly ID/MAC pin gate with synthetic device data."""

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
TEST = ROOT / "tests/shelly-device-pin-stage-native.cpp"


def main():
    """Compile and validate strict identity pinning without hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (ARDUINO / "ArduinoJson.h").is_file():
        raise RuntimeError("Native compiler or pinned ArduinoJson missing")
    with TemporaryDirectory(prefix="usp-shelly-device-pin-") as folder:
        executable = Path(folder) / "pin-test"
        command = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                   "-fsanitize=undefined", "-fno-sanitize-recover=all",
                   "-I", str(ARDUINO), "-I", str(STAGE),
                   str(TEST), "-o", str(executable)]
        subprocess.run(command, check=True, timeout=90)
        subprocess.run([str(executable)], check=True, timeout=30)
    logger.info("SHELLY_DEVICE_PIN_STAGE_NATIVE=PASS synthetic_only")


if __name__ == "__main__":
    main()
