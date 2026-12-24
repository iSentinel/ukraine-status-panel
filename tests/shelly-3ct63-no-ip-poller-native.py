#!/usr/bin/env python3
"""Verify no-IP 3CT63 migration is fail-closed in real candidate C++ code."""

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
SOURCE = ROOT / "tests/shelly-3ct63-no-ip-poller-native.cpp"


def execute() -> str:
    """Compile and exercise the actual future C++ poller under UBSan."""
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson or compiler unavailable")
    with TemporaryDirectory(prefix="usp-3ct63-no-ip-") as directory:
        binary = Path(directory) / "no-ip-poller"
        command = [
            compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", str(INCLUDE), "-I", str(STAGE),
            "-I", str(ROOT / "firmware/include"), str(SOURCE),
            "-o", str(binary),
        ]
        subprocess.run(command, check=True, timeout=90)
        result = subprocess.run(
            [str(binary)], check=True, text=True,
            capture_output=True, timeout=35,
        )
    if "SHELLY_3CT63_NO_IP_CPP=PASS" not in result.stdout:
        raise ValueError("Expected C++ protective gate not observed")
    return result.stdout.strip()


def main() -> None:
    """Require only local C++ sources, never contact physical Shelly."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("{} no_ota=1", execute())


if __name__ == "__main__":
    main()
