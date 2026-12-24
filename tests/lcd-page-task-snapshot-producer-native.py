#!/usr/bin/env python3
"""Check bounded future-only C++ LCD snapshots against Python decoder."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def compile_model(directory):
    """Compile the host-only producer under UBSan and strict warnings."""
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("Missing host g++ compiler")
    binary = Path(directory) / "future-snapshot-producer"
    command = [compiler, "-std=c++17", "-O1", "-Wall", "-Wextra",
               "-Werror", "-pedantic", "-fsanitize=undefined",
               "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
               str(ROOT / "tests/lcd-page-task-snapshot-producer-native.cpp"),
               "-o", str(binary)]
    subprocess.run(command, check=True, capture_output=True,
                   text=True, timeout=80)
    return binary


def verify_pair(binary):
    """Require C++ output and Python snapshot policy to agree."""
    path = ROOT / "tests/lcd-page-atomic-snapshot-native.py"
    spec = spec_from_file_location("future_snapshot_parser", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    proc = subprocess.run([str(binary)], check=True, text=True,
                          capture_output=True, timeout=30)
    assert "FUTURE_TASK_SNAPSHOT_PRODUCER_MODEL=PASS" in proc.stdout
    assert "CONSTRUCTOR_BOUNDARIES=PASS cases=8" in proc.stdout
    items = dict(line.split(" ", 1) for line in proc.stdout.splitlines()
                 if line.startswith("SNAPSHOT_"))
    assert len(items) == 3
    assert module.parse_snapshot(items["SNAPSHOT_NORMAL"], 1)["valid"]
    state = module.parse_snapshot(items["SNAPSHOT_COUNT_SATURATED"], 1)
    assert state["status"] == "SATURATED_NO_GO" and not state["valid"]
    try:
        module.parse_snapshot(items["SNAPSHOT_GENERATION_SATURATED"], 1)
    except ValueError:
        return 3
    raise AssertionError("Exhausted generation was accepted")


def main():
    """Run strictly offline with no firmware build or panel contact."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-snapshot-producer-") as folder:
        count = verify_pair(compile_model(folder))
    logger.info("LCD_TASK_SNAPSHOT_CPP_PYTHON=PASS cases={} future_only=True",
                count)


if __name__ == "__main__":
    main()
