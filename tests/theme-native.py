#!/usr/bin/env python3
"""Check the panel themes (Classic, Glass, Tiles) on this computer.

Builds tests/theme-native.cpp against include/usp_theme*.h and a tiny LVGL
stand-in (tests/theme_host/lvgl.h), then runs it. It checks the colour
rules, the UA/RU/EN texts, how screens are repainted and the run-time
colour helpers.

Example:
    python3 tests/theme-native.py
"""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    """Compile and run the checks; return the process exit code."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "theme-native"
        build = ["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I", str(ROOT / "tests/theme_host"), "-I", str(ROOT / "include"),
                 str(ROOT / "tests/theme-native.cpp"), "-o", str(binary)]
        if subprocess.run(build, check=False).returncode != 0:
            logger.error("THEME_NATIVE=FAIL build")
            return 1
        result = subprocess.run([str(binary)], capture_output=True, text=True, check=False)
    print(result.stdout, end="")
    if result.returncode != 0:
        logger.error("THEME_NATIVE=FAIL")
        return 1
    logger.info("THEME_NATIVE=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
