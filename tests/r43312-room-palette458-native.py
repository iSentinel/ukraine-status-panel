#!/usr/bin/env python3
"""Assert exact .458 Room quality palette parity and fail-closed mutations."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / ("firmware/ukraine-status-panel-power-style-"
                 "pilot-preview-0.115.457-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-room-palette-"
                 "pilot-preview-0.115.458-dev.yaml")
HEADER = ROOT / "include/usp_ui_room_quality_palette458.h"
FIXTURE = ROOT / "tests/r43312-room-palette458-native.cpp"
PINS = {
    PARENT: "b3623a2f555d235003787edad2e655167ee13789211e796d9efaccee9a8d7d10",
    TARGET: "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a",
    HEADER: "9061ffbb516c9926f59c2474d134934fff909c7cea761611d1482ad85b83b924",
}


def verify() -> None:
    """Require reviewed inputs and only the intended parent-to-pilot diff."""
    for path, expected in PINS.items():
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Room palette or candidate source SHA drifted")
    script = ROOT / "scripts/derive-r43312-room-palette458.py"
    spec = importlib.util.spec_from_file_location("room458_source", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if module.derived() != TARGET.read_text():
        raise ValueError("Unexpected changes outside Room style palette")
    for method in ("temperature(cached)", "humidity(cached)", "status(health)"):
        if TARGET.read_text().count("usp_ui_room_quality_palette458::" + method) != 1:
            raise ValueError("Room LCD did not consume the named palette")


def compile_host(folder: Path) -> bool:
    """Use actual C++ headers under sanitizers and return test status."""
    binary = folder / "palette"
    args = [shutil.which("g++") or "g++", "-std=c++17", "-O1",
            "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(folder), "-I", str(ROOT / "include"),
            str(FIXTURE), "-o", str(binary)]
    built = subprocess.run(args, capture_output=True, timeout=50)
    if built.returncode:
        return False
    result = subprocess.run([str(binary)], capture_output=True, timeout=15)
    return result.returncode == 0


def mutants() -> int:
    """Reject changed cache/text colors and missing/failed state confusion."""
    changes = (
        ("CACHED = 0xFACC15", "CACHED = 0x4ADE80"),
        ("TEMPERATURE = 0xF8FAFC", "TEMPERATURE = 0xFACC15"),
        ("HUMIDITY = 0x38BDF8", "HUMIDITY = 0xFACC15"),
        ("LIVE = 0x4ADE80", "LIVE = 0xFACC15"),
        ("MISSING = 0x91A8B2", "MISSING = 0x4ADE80"),
        ("state == State::Live ? LIVE", "state == State::Live ? CACHED"),
        ("state == State::Missing ? MISSING", "state == State::Missing ? LIVE"),
    )
    rejected = 0
    with TemporaryDirectory(prefix="room458-bad-quality-") as name:
        for index, (old, new) in enumerate(changes):
            source = HEADER.read_text()
            if source.count(old) != 1:
                raise ValueError("Negative Room color test anchor changed")
            folder = Path(name) / str(index)
            folder.mkdir()
            (folder / HEADER.name).write_text(source.replace(old, new))
            if not compile_host(folder):
                rejected += 1
    return rejected


def main() -> None:
    """Validate source-only palette, not physical sensor or LCD acceptance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify()
    with TemporaryDirectory(prefix="room458-valid-quality-") as name:
        if not compile_host(Path(name)):
            raise ValueError("Original Room state and RGB contract failed")
    if mutants() != 7:
        raise ValueError("Unsafe Room quality mutation was accepted")
    logger.info("R43312_ROOM_PALETTE458=SOURCE_HOST_PASS "
                "states=4 variants=8 mutations=7 "
                "physical=NO_GO ota=0")


if __name__ == "__main__":
    main()
