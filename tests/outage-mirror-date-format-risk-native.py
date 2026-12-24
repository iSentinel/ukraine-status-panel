#!/usr/bin/env python3
"""Demonstrate bounded mirror-date truncation risk on frozen .452 source."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "tests/outage-mirror-date-format-risk-native.cpp"
OLD = ROOT / "components/usp_outage/outage_client.cpp"
FROZEN = ROOT / ("artifacts/review433-region-watch452-20261119/"
                 "frozen-452/build-evidence.json")


def check_source() -> None:
    """Verify this is the unchanged, precisely pinned firmware code."""
    source = OLD.read_text()
    pins = json.loads(FROZEN.read_text())["source_pins"]
    name = "components/usp_outage/outage_client.cpp"
    if sha256(OLD.read_bytes()).hexdigest() != pins[name]:
        raise ValueError("Outage client source changed after .452 build")
    start = source.index("bool OutageClient::parse_mirror_day_(")
    end = source.index("bool OutageClient::parse_day_(", start)
    relevant = source[start:end]
    if ('char date[11];' not in relevant
            or 'std::snprintf(date, sizeof(date),' not in relevant
            or 'valid_calendar_date' in relevant):
        raise ValueError("Mirror date code no longer matches the known warning")


def run() -> str:
    """Compile the host fixture with UBSan, without building ESP32 firmware."""
    with TemporaryDirectory(prefix="outage-date-repro-") as directory:
        binary = Path(directory) / "outage-date"
        command = [
            shutil.which("g++") or "g++", "-std=c++17", "-O1",
            "-Wall", "-Wextra", "-fsanitize=undefined",
            "-fno-sanitize-recover=all",
            "-I", str(ROOT / "components/usp_outage"),
            str(CPP), "-o", str(binary),
        ]
        subprocess.run(command, check=True, capture_output=True, timeout=70)
        result = subprocess.run([str(binary)], text=True,
                                capture_output=True, timeout=20)
        if result.returncode or "OUTAGE_MIRROR_DATE_RISK=REPRODUCED" not in result.stdout:
            raise ValueError("Legacy date truncation reproduction failed")
        return result.stdout.strip()


def main() -> None:
    """Record a software-only defect, not a fixed production candidate."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_source()
    logger.info("{}", run())
    logger.info("MIRROR_DATE_SOURCE=.452_UNCHANGED "
                "suggest_validate_calendar_before_snprintf ota=0")


if __name__ == "__main__":
    main()
