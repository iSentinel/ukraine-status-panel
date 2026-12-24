#!/usr/bin/env python3
"""Check .452 region watch gap/ID logic with version-pinned host tests."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "include/usp_fullscreen_region_watch.h"
HEADER = ROOT / "include/usp_fullscreen_region_watch_452.h"
CPP = ROOT / "tests/r43318-region-watch-452-acceptance-native.cpp"
MATRIX = ROOT / "tests/r43318-region-watch452-matrix-native.cpp"
OLD = ROOT / "firmware/ukraine-status-panel-pro3em-phase-quality-preview-0.115.451-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-region-watch-safe-preview-0.115.452-dev.yaml"
FROZEN = ROOT / ("artifacts/review433-pro3em-phase-quality451-20261119/"
                 "frozen-451/build-evidence.json")


def scope() -> None:
    """Ensure only version, build path and region-watch header changed."""
    previous = OLD.read_text()
    edited = NEW.read_text()
    replacements = (
        ('  firmware_version: "0.115.451-dev"',
         '  firmware_version: "0.115.452-dev"'),
        ('  build_path: .esphome/build/usp-pro3em-phase-quality-preview-0-115-451',
         '  build_path: .esphome/build/usp-region-watch-safe-preview-0-115-452'),
        ('    - include/usp_fullscreen_region_watch.h',
         '    - include/usp_fullscreen_region_watch_452.h'),
    )
    for old, new in replacements:
        if previous.count(old) != 1:
            raise ValueError("Original .451 YAML drifted")
        previous = previous.replace(old, new)
    if previous != edited:
        raise ValueError("Unexpected .452 changes outside watch implementation")
    pins = json.loads(FROZEN.read_text())["source_pins"]
    name = "include/usp_fullscreen_region_watch.h"
    if sha256(ORIGINAL.read_bytes()).hexdigest() != pins[name]:
        raise ValueError("Frozen .451 region tracker was modified")
    if "include/usp_fullscreen_region_watch_452.h" in pins:
        raise ValueError("New isolated header was part of older .451")


def run_native(directory: Path, output: Path, fixture: Path = CPP) -> subprocess.CompletedProcess:
    """Build real preview watcher with UBSan, no device or ESP-IDF activity."""
    cmd = [
        shutil.which("g++") or "g++", "-std=c++17", "-O1",
        "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", "-I", str(directory),
        "-I", str(ROOT / "include"),
        "-I", str(ROOT / "components/usp_neptun"), str(fixture),
        "-o", str(output),
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=70)
    return subprocess.run([str(output)], capture_output=True,
                          text=True, timeout=30)


def negative_sources(folder: Path) -> int:
    """Reject removing the duplicate-ID or stale-baseline guard."""
    original = HEADER.read_text()
    modifications = (
        ("if (seen) return true;", "if (seen) return false;"),
        ("      this->reset();\n      last_.region = selected_region;",
         "      last_.available = false;\n      last_.region = selected_region;"),
    )
    count = 0
    for index, (before, after) in enumerate(modifications):
        if original.count(before) != 1:
            raise ValueError("Preview .452 mutation anchor changed")
        directory = folder / f"negative{index}"
        directory.mkdir()
        (directory / HEADER.name).write_text(original.replace(before, after))
        result = run_native(directory, directory / "region-test")
        if result.returncode == 0:
            raise ValueError("Unsafe region-watch regression was accepted")
        count += 1
    return count


def original_host_cases(folder: Path) -> None:
    """Run old scenario set using a copied fixture that includes .452."""
    old = (ROOT / "tests/fullscreen-region-watch-native.cpp").read_text()
    before = '#include "usp_fullscreen_region_watch.h"'
    if old.count(before) != 1:
        raise ValueError("Host reference fixture include changed")
    fixture = folder / "old-watch-cases.cpp"
    fixture.write_text(old.replace(
        before, '#include "usp_fullscreen_region_watch_452.h"'))
    command = [
        sys.executable, str(ROOT / "tests/fullscreen-region-watch-native.py"),
        "--config", str(NEW), "--header", str(HEADER),
        "--fixture", str(fixture),
    ]
    run = subprocess.run(command, capture_output=True, text=True, timeout=90)
    if run.returncode or "REGION_WATCH_NATIVE=PASS" not in run.stderr:
        raise ValueError("Original region-watch map/scenario cases failed")


def main() -> None:
    """Attest the scoped new header plus old and new behavioral checks."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    scope()
    expected_sha = sha256(HEADER.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix="region-watch452-") as temporary:
        folder = Path(temporary)
        good = run_native(ROOT / "include", folder / "region-test")
        if (good.returncode or "R43318_WATCH452_NATIVE=PASS" not in good.stdout):
            raise ValueError("Safe region-watch event model failed")
        original_host_cases(folder)
        matrix = run_native(ROOT / "include", folder / "matrix", MATRIX)
        if matrix.returncode or "cases=6425" not in matrix.stdout:
            raise ValueError("25-region reordering matrix failed")
        negative = negative_sources(folder)
    if expected_sha != sha256(HEADER.read_bytes()).hexdigest():
        raise ValueError("Preview source changed during host tests")
    logger.info("R43318_WATCH452=PASS 25_masks=1 "
                "new_gap_safety=1 duplicates=1 mutations={} ota=0", negative)


if __name__ == "__main__":
    main()
