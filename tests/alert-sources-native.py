#!/usr/bin/env python3
"""Test the alert services: siren.pp.ua, Kyiv Digital and the change to NEPTUN.

Needs g++, zlib and the ArduinoJson sources: set USP_ARDUINOJSON_INCLUDE to
their src folder. The lists in tests/fixtures/alerts were recorded from both
services at the same moment. No device or network is used.
"""
import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/alerts"
BUILD = ROOT / "firmware/.esphome/build/ukraine-status-panel"
JSON_LIBRARY = BUILD / "managed_components/bblanchon__arduinojson/src"


def recorded_at() -> str:
    """Return the moment of the recording, in seconds since 1970."""
    return (FIXTURES / "recorded-at.txt").read_text().strip()


def main() -> None:
    """Compile the real headers with memory checks and run the cases."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    library = os.environ.get("USP_ARDUINOJSON_INCLUDE", str(JSON_LIBRARY))
    with TemporaryDirectory(prefix="usp-alert-sources-") as directory:
        binary = Path(directory) / "test"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             "-isystem", library, "-I", str(ROOT / "components/usp_neptun"),
             "-I", str(ROOT / "include"),
             str(ROOT / "tests/alert-sources-native.cpp"),
             str(ROOT / "components/usp_neptun/neptun_alert_parser.cpp"),
             "-lz", "-o", str(binary)],
            check=True)
        result = subprocess.run(
            [str(binary), str(FIXTURES), recorded_at()],
            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    logger.info("{}", result.stdout.strip())


if __name__ == "__main__":
    main()
