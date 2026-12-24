#!/usr/bin/env python3
"""Test .447 read-only update edge logic and stale-state notification."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "components/usp_shelly_pro3em_edge"
SOURCE = COMPONENT / "shelly_pro3em_client.cpp"
HEADER = COMPONENT / "pro3em_freshness.h"
TEST = ROOT / "tests/shelly-pro3em-edge-native.cpp"


def verify_wiring() -> None:
    """Demand that the actual ESPHome event loop uses the edge helper."""
    source = SOURCE.read_text()
    for marker in (
        "const bool fresh = this->snapshot().complete;",
        "this->last_ui_fresh_.exchange(fresh)",
        "should_notify_ui(pending, previous, fresh)",
        "this->update_trigger_.trigger();",
    ):
        if marker not in source:
            raise ValueError("Missing LCD freshness notification: " + marker)


def test_compiler(include: Path, target: Path) -> bool:
    """Compile the actual header and return whether host QA passes."""
    args = [
        shutil.which("g++") or "g++", "-std=c++17",
        "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", "-I", str(include),
        str(TEST), "-o", str(target),
    ]
    subprocess.run(args, check=True, capture_output=True, timeout=90)
    run = subprocess.run([str(target)], capture_output=True,
                         text=True, timeout=35)
    return run.returncode == 0 and "PRO3EM_EDGE_NATIVE=PASS" in run.stdout


def main() -> None:
    """Prove normal and intentionally broken network-loss notifications."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify_wiring()
    with TemporaryDirectory(prefix="usp-pro3em-edge-") as directory:
        temp = Path(directory)
        assert test_compiler(COMPONENT, temp / "good")
        original = HEADER.read_text()
        old = "return pending || previous_fresh != current_fresh;"
        assert original.count(old) == 1
        mutant = temp / "mutant"
        mutant.mkdir()
        (mutant / HEADER.name).write_text(
            original.replace(
                old,
                "return pending || (!previous_fresh && current_fresh);"))
        assert not test_compiler(mutant, temp / "bad")
    logger.info("PRO3EM_EDGE_NATIVE=PASS state_transitions=9 "
                "negative_mutation=DETECTED ota=0")


if __name__ == "__main__":
    main()
