#!/usr/bin/env python3
"""Compile three-phase warning UI policy and reject missing L3 flags."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "include/usp_pro3em_health_448.h"
SOURCE = ROOT / "tests/shelly-pro3em-warning448-native.cpp"
YAML = ROOT / "firmware/ukraine-status-panel-pro3em-warning-preview-0.115.448-dev.yaml"
PREVIOUS = ROOT / "firmware/ukraine-status-panel-pro3em-edge-preview-0.115.447-dev.yaml"
PIN_447 = "a36610e2d649858d0a5b3769cec5ed80727bb813551518ac71ca44db511e7275"


def compile_test(directory: Path, binary: Path) -> bool:
    """Compile one real header and execute the native C++ assertions."""
    args = [
        shutil.which("g++") or "g++", "-std=c++17", "-O1",
        "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", "-I", str(directory),
        str(SOURCE), "-o", str(binary),
    ]
    subprocess.run(args, check=True, capture_output=True, timeout=60)
    run = subprocess.run([str(binary)], capture_output=True,
                         text=True, timeout=20)
    return run.returncode == 0 and "PRO3EM_448_WARNING_NATIVE=PASS" in run.stdout


def verify_yaml(source: str) -> None:
    """Require one coherent sample and a warning mark on every phase."""
    markers = (
        f'firmware_version: "{YAML.stem.partition("-preview-")[2]}"',
        "include/usp_pro3em_health_448.h",
        "const auto sample = id(shelly_em_client).snapshot();",
        "index < 3; ++index",
        "status.warning_mask |=",
        "usp_pro3em_health_448::web_status(status)",
        'shelly.channels[2].warning ? "!" : ""',
    )
    for marker in markers:
        if marker not in source:
            raise ValueError("Missing three-phase warning contract: " + marker)
    if "const auto c1 = id(shelly_em_client).channel(1);" in source:
        raise ValueError("Old torn warning status path still present")


def main() -> None:
    """Validate real source and a deliberately broken L3-only UI path."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    assert sha256(PREVIOUS.read_bytes()).hexdigest() == PIN_447
    verify_yaml(YAML.read_text())
    with TemporaryDirectory(prefix="usp-pro3em448-") as directory:
        temp = Path(directory)
        assert compile_test(HEADER.parent, temp / "good")
        original = HEADER.read_text()
        needle = "if (state.warning_mask != 0)"
        assert original.count(needle) == 1
        mutated = temp / HEADER.name
        mutated.write_text(original.replace(
            needle, "if ((state.warning_mask & 0x03U) != 0)"))
        assert not compile_test(temp, temp / "bad")
    logger.info("PRO3EM_WARNING448_NATIVE=PASS masks=7 "
                "mutation_l3_missing=REJECTED previous447=UNCHANGED")


if __name__ == "__main__":
    main()
