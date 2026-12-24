#!/usr/bin/env python3
"""Compile and run the credential-free ESP32 Web UI QR URL helper."""

import argparse
from pathlib import Path
import subprocess
import tempfile

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/webui-qr-url-native.cpp"


def run():
    """Build only a host-side C++ test binary, never firmware."""
    with tempfile.TemporaryDirectory(prefix="usp-webui-qr-native-") as name:
        output = Path(name) / "qr-url-test"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-I", str(ROOT / "include"),
             str(SOURCE), "-o", str(output)],
            check=True, timeout=60)
        result = subprocess.run(
            [str(output)], text=True, capture_output=True,
            check=True, timeout=15)
    if "WEBUI_QR_URL_NATIVE=PASS" not in result.stdout:
        raise AssertionError("QR URL host verification did not pass")
    logger.info(result.stdout.strip())


def main():
    """Keep test discovery and -h/--help consistent with host QA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()


if __name__ == "__main__":
    main()
