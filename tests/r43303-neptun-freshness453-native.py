#!/usr/bin/env python3
"""Verify R43303 timestamp, position age and replay guards on frozen .453."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "components/usp_neptun/neptun_freshness_policy.h"
COMPONENT = ROOT / "components/usp_neptun"
MANIFEST = ROOT / ("artifacts/review433-outage-date453-20261119/"
                   "frozen-453/build-evidence.json")
FIXTURE = ROOT / "tests/r43303-neptun-freshness453-native.cpp"


def check_pins() -> None:
    """Require exact source compiled into the .453 artifact."""
    pinned = json.loads(MANIFEST.read_text())["source_pins"]
    name = "components/usp_neptun/neptun_freshness_policy.h"
    if sha256(SRC.read_bytes()).hexdigest() != pinned[name]:
        raise ValueError("Frozen Neptun .453 policy was modified")


def host_binary(header: Path, directory: Path) -> str:
    """Compile one native matrix with UBSan, no device calls."""
    binary = directory / "freshness"
    command = [
        shutil.which("g++") or "g++", "-std=c++17",
        "-Wall", "-Wextra", "-Werror", "-O1",
        "-fsanitize=undefined", "-fno-sanitize-recover=all",
        "-I", str(header), "-I", str(COMPONENT),
        str(FIXTURE), "-o", str(binary),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=70)
    output = subprocess.run([str(binary)], capture_output=True,
                            text=True, timeout=30)
    return output.stdout if output.returncode == 0 else ""


def mutated(host: Path) -> int:
    """Reject broadening source age/future skew and accepting replays."""
    source = SRC.read_text()
    changes = (
        ("THREAT_SOURCE_MAX_AGE_SECONDS = 300U",
         "THREAT_SOURCE_MAX_AGE_SECONDS = 301U"),
        ("THREAT_FUTURE_SKEW_SECONDS = 90U",
         "THREAT_FUTURE_SKEW_SECONDS = 91U"),
        ("return previous == 0 || source >= previous;",
         "return previous == 0 || source > previous;"),
    )
    rejected = 0
    for index, (before, after) in enumerate(changes):
        if source.count(before) != 1:
            raise ValueError("Freshness policy mutation anchor changed")
        directory = host / f"mutation-{index}"
        directory.mkdir()
        (directory / SRC.name).write_text(source.replace(before, after))
        if not host_binary(directory, directory):
            rejected += 1
    return rejected


def main() -> None:
    """Prove stale replay and point TTL boundary without changing firmware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_pins()
    with TemporaryDirectory(prefix="r43303-neptun-") as name:
        directory = Path(name)
        normal = host_binary(COMPONENT, directory)
        if "R43303_NEPTUN_FRESHNESS453=PASS" not in normal:
            raise ValueError("Frozen source freshness matrix failed")
        rejects = mutated(directory)
    if rejects != 3:
        raise ValueError("Unsafe stale/replay policy mutation passed")
    logger.info("R43303_NEPTUN_FRESHNESS453=PASS "
                "age=1201 future=201 replay=101 mutations={}", rejects)


if __name__ == "__main__":
    main()
