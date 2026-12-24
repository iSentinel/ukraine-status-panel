#!/usr/bin/env python3
"""Run the Neptun source timestamp and moving point-age native contract."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def check_client_bindings() -> None:
    """Guard the actual client paths against an accidental policy disconnect."""
    source = (ROOT / "components/usp_neptun/neptun_client.cpp").read_text()
    header = (ROOT / "components/usp_neptun/neptun_client.h").read_text()
    patterns = (
        "threat_source_acceptable(",
        "threat_now_epoch()",
        "filter_threat_snapshot(copy, threat_now_epoch())",
        "!threat_epoch_fresh(threat_now_epoch()",
    )
    if any(pattern not in source for pattern in patterns):
        raise RuntimeError("Production Neptun freshness policy not bound")
    if "Snapshot snapshot() const;" not in header:
        raise RuntimeError("Public snapshot still bypasses freshness filtering")


def main() -> None:
    """Compile native policy and exercise expiry without live device I/O."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_client_bindings()
    with TemporaryDirectory(prefix="usp-neptun-freshness-") as directory:
        binary = Path(directory) / "freshness"
        command = [
            shutil.which("g++") or "g++",
            "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(ROOT / "components/usp_neptun"),
            str(ROOT / "tests/neptun-source-freshness-native.cpp"),
            "-o", str(binary),
        ]
        subprocess.run(command, check=True)
        result = subprocess.run([str(binary)], text=True,
                                capture_output=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        logger.info("{}", result.stdout.strip())


if __name__ == "__main__":
    main()
