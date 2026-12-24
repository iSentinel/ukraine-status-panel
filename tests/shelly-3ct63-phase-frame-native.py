#!/usr/bin/env python3
"""Test future-only Shelly 3CT63 phase completeness without device access."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
JSON_INCLUDE = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
                "managed_components/bblanchon__arduinojson/src")
STAGE = ROOT / "prototypes/shelly-multimodel"
FIXTURE = ROOT / "tests/shelly-3ct63-phase-frame-native.cpp"


def run_native() -> str:
    """Compile strict three-phase contract with UBSan and bounded execution."""
    compiler = shutil.which("g++")
    if not compiler or not (JSON_INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson or compiler missing")
    with TemporaryDirectory(prefix="usp-3ct63-phases-") as folder:
        binary = Path(folder) / "phase-frame"
        args = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(JSON_INCLUDE), "-I", str(STAGE),
            str(FIXTURE), "-o", str(binary),
        ]
        subprocess.run(args, check=True, timeout=90)
        result = subprocess.run(
            [str(binary)], check=True, capture_output=True,
            text=True, timeout=40,
        )
    if "SHELLY_3CT63_PHASE_FRAME_NATIVE=PASS" not in result.stdout:
        raise ValueError("Missing future-only 3-phase acceptance proof")
    return result.stdout.strip()


def main() -> None:
    """Run offline only; never claim real meter phase acceptance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("{} device_contacted=0 ota=0", run_native())


if __name__ == "__main__":
    main()
