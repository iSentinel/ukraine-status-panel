#!/usr/bin/env python3
"""Check the rules of the home-region alert window on a computer.

Builds tests/own-alert-native.cpp with memory checks and runs it, then checks
that the profile connects the rules to the window, the buzzer and the source.
Needs g++. No panel or network is used.
"""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / ("firmware/ukraine-status-panel-features-"
                  "preview-0.115.483-dev.yaml")
WIRING = (
    "- include/usp_own_alert.h",
    "- script.execute: own_alert_tick",
    "id: own_alert_window",
    "id(selected_threat_official) = value.official;",
    "own::watcher().tick(",
)


def check_rules() -> None:
    """Compile and run the C++ checks."""
    with TemporaryDirectory(prefix="usp-own-alert-") as directory:
        program = Path(directory) / "test"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             "-I", str(ROOT / "include"),
             str(ROOT / "tests/own-alert-native.cpp"), "-o", str(program)],
            check=True)
        result = subprocess.run([str(program)], capture_output=True, text=True)
    logger.info("{}", result.stdout.strip())
    if result.returncode:
        raise SystemExit(result.stderr or "own alert rules failed")


def check_wiring() -> None:
    """The profile must call the rules; otherwise they do nothing."""
    profile = PROFILE.read_text(encoding="utf-8")
    missing = [text for text in WIRING if text not in profile]
    if missing:
        raise SystemExit(f"Not connected in the profile: {missing}")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_rules()
    check_wiring()
    logger.info("OWN_ALERT=PASS")
