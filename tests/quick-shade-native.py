#!/usr/bin/env python3
"""Check the quick settings shade and page turn helpers on this computer.

The test builds tests/quick-shade-native.cpp together with the real headers
from include/ and a small LVGL stand-in from tests/quick_shade_host/. It
checks the pull, close and blocking rules of the shade, its texts, the
optional slide effect and the page dots.

This is a logic check only. It does not prove how the animation looks or
how fast it runs on the panel; that still needs a check on the hardware.

Example:
    python3 tests/quick-shade-native.py
"""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "tests/quick_shade_host"
# Real headers under test. They are copied next to the stand-ins, so their
# own #include "usp_lcd_navigation_controller.h" finds the stand-in.
HEADERS = (
    "usp_quick_shade.h",
    "usp_quick_shade_text.h",
    "usp_page_motion.h",
    "usp_swipe_navigation.h",
)


def arguments():
    """Read the command line options."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--compiler", default="c++",
                        help="C++ compiler to use (default: c++)")
    parser.add_argument("--no-sanitize", action="store_false", dest="sanitize",
                        help="build without address and undefined checks")
    return parser.parse_args()


def prepare(folder):
    """Copy the real headers and the LVGL stand-ins into one folder."""
    for name in HEADERS:
        shutil.copyfile(ROOT / "include" / name, folder / name)
    for stand_in in HOST.glob("*.h"):
        shutil.copyfile(stand_in, folder / stand_in.name)


def build_and_run(args, folder):
    """Compile the test program, run it and return its exit code."""
    binary = folder / "quick-shade-native"
    command = [args.compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
               "-I", str(folder), str(ROOT / "tests/quick-shade-native.cpp"),
               "-o", str(binary)]
    if args.sanitize:
        command[1:1] = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
    built = subprocess.run(command, capture_output=True, text=True, check=False)
    if built.returncode != 0:
        logger.error("Build failed:\n{}", built.stderr[-4000:])
        return built.returncode
    run = subprocess.run([str(binary)], capture_output=True, text=True, check=False)
    output = (run.stdout + run.stderr).strip()
    (logger.info if run.returncode == 0 else logger.error)(output)
    return run.returncode


def main():
    """Run the check in a temporary folder that is removed afterwards."""
    args = arguments()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        prepare(folder)
        return build_and_run(args, folder)


if __name__ == "__main__":
    sys.exit(main())
