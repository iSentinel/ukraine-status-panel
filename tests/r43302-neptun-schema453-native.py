#!/usr/bin/env python3
"""Check original frozen .453 alert scanner on malformed nested JSON payloads."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PINS = ROOT / ("artifacts/review433-outage-date453-20261119/"
               "frozen-453/build-evidence.json")
CPP = ROOT / "tests/r43302-neptun-schema453-native.cpp"
COMPONENT = ROOT / "components/usp_neptun"


def source_pins() -> None:
    """Keep the original scanner source and grammar tied to .453."""
    manifest = json.loads(PINS.read_text())
    for name in ("neptun_alert_parser.cpp", "neptun_alert_parser.h",
                 "neptun_alert_schema.h", "neptun_json_string.h"):
        path = COMPONENT / name
        expected = manifest["source_pins"]["components/usp_neptun/" + name]
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen Neptun .453 source changed: " + name)


def run() -> str:
    """Compile original real source against strict malformed fixture."""
    with TemporaryDirectory(prefix="r43302-neptun453-") as folder:
        executable = Path(folder) / "scanner"
        command = [
            shutil.which("g++") or "g++",
            "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(COMPONENT), str(CPP),
            str(COMPONENT / "neptun_alert_parser.cpp"),
            "-o", str(executable),
        ]
        subprocess.run(command, check=True, capture_output=True, timeout=90)
        result = subprocess.run(
            [str(executable)], capture_output=True,
            text=True, timeout=35,
        )
        if result.returncode:
            raise ValueError("Neptun .453 nested schema failed: " + result.stderr[:900])
        return result.stdout.strip()


def main() -> None:
    """Prevent malformed source data from clearing valid regional alerts."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source_pins()
    result = run()
    if "R43302_NESTED_SCHEMA453=PASS invalid60 valid6" not in result:
        raise ValueError("Expected schema test coverage is missing")
    logger.info("R43302_NEPTUN_SCHEMA453=PASS invalid60 valid6 "
                "frozen_source=1 ota=0")


if __name__ == "__main__":
    main()
