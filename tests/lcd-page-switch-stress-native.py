#!/usr/bin/env python3
"""Verify 100,000 host-only logical page transitions and counter boundaries."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


def locate_project():
    """Find the existing source checkout without a fixed server path."""
    marker = Path("tests/lcd-page-task-snapshot-producer-native.cpp")
    for parent in Path(__file__).resolve().parents:
        if (parent / marker).is_file():
            return parent
    raise FileNotFoundError("Cannot locate the LCD snapshot producer source")


def verify():
    """Compile native sanitizer stress and check fixed-seed summary."""
    project = locate_project()
    source = Path(__file__).with_name("lcd-page-switch-stress-native.cpp")
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("g++ is required for native stress validation")
    with TemporaryDirectory(prefix="usp-page-stress-") as location:
        binary = Path(location) / "page-switch-stress"
        command = [compiler, "-std=c++20", "-O1", "-Wall", "-Wextra",
                   "-Werror", "-pedantic", "-fsanitize=undefined",
                   "-fno-sanitize-recover=all", "-I",
                   str(project / "tests"), str(source), "-o", str(binary)]
        subprocess.run(command, capture_output=True, check=True,
                       text=True, timeout=100)
        result = subprocess.run([str(binary)], capture_output=True,
                                check=True, text=True, timeout=40)
    required = ("RANDOMIZED_PAGE_REQUESTS=PASS cases=100000 changes=80537",
                "BOUNDARY_PAGE_REQUESTS=PASS tests=2")
    if not all(item in result.stdout for item in required):
        raise AssertionError("LCD page-switch reference count mismatch")
    return len(required)


def main():
    """Run offline producer stress with standard -h/--help."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    cases = verify()
    logger.info("LCD_PAGE_SWITCH_STRESS=PASS categories={} host_only=True",
                cases)


if __name__ == "__main__":
    main()
