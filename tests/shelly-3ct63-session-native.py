#!/usr/bin/env python3
"""Test an isolated 3CT63 session under synthetic power and network failures."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
           "managed_components/bblanchon__arduinojson/src")
PROTOTYPE = ROOT / "prototypes/shelly-multimodel"
SOURCE = ROOT / "tests/shelly-3ct63-session-native.cpp"


def run_test() -> str:
    """Compile the future-only state machine and test with UBSan."""
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson and compiler are required")
    with TemporaryDirectory(prefix="usp-3ct63-session-") as directory:
        binary = Path(directory) / "three-phase-session"
        cmd = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(INCLUDE), "-I", str(PROTOTYPE),
            str(SOURCE), "-o", str(binary),
        ]
        subprocess.run(cmd, check=True, timeout=90)
        result = subprocess.run(
            [str(binary)], check=True, capture_output=True,
            text=True, timeout=40,
        )
    if "SHELLY_3CT63_SESSION_NATIVE=PASS" not in result.stdout:
        raise ValueError("Session QA marker not found")
    return result.stdout.strip()


def main() -> None:
    """Run offline without device access or changes to production."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source = (ROOT / "firmware/ukraine-status-panel.yaml").read_text()
    if "shelly_3ct63_session_stage.h" in source:
        raise RuntimeError("Future session unexpectedly linked to production")
    logger.info("{} ota=0", run_test())


if __name__ == "__main__":
    main()
