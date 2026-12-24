#!/usr/bin/env python3
"""Check the Spotify sleep timer and air-raid alert rules on a computer.

Compiles include/usp_spotify_extras.h with a small test program
(tests/spotify_extras_host/main.cpp) using address and undefined-behaviour
checks, runs it, and checks that the panel profile wires the helper up.
Nothing is sent to a device or to Spotify.

Usage:
    python3 tests/spotify-extras-native.py
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / (
    "firmware/ukraine-status-panel-design-polish-preview-0.115.482-dev.yaml")


def run_native() -> None:
    """Compile and run the rule checks with sanitizers."""
    with tempfile.TemporaryDirectory(prefix="usp-spotify-extras-") as tmp:
        binary = Path(tmp) / "test"
        command = [
            "g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(ROOT / "include"),
            str(ROOT / "tests/spotify_extras_host/main.cpp"),
            "-o", str(binary),
        ]
        subprocess.run(command, check=True, timeout=120)
        subprocess.run([str(binary)], check=True, timeout=30)


def require(condition: bool, message: str) -> None:
    """Stop with a clear message when a check fails (works under python -O)."""
    if not condition:
        raise AssertionError(message)


def check_profile() -> None:
    """Check the profile includes the helper and runs it every second."""
    text = PROFILE.read_text()
    tick = text.index("# WEB_RUNTIME_BEGIN: spotify-local-tick")
    tick_end = text.index("# WEB_RUNTIME_END: spotify-local-tick", tick)
    require("script.execute: spotify_extras_tick" in text[tick:tick_end],
            "the one-second tick must run spotify_extras_tick")
    require("- include/usp_spotify_extras.h" in text,
            "the profile must include usp_spotify_extras.h")
    require(text.count("rules.sent(") == 2,
            "both automatic commands must report back to the rules")
    require("id: spotify_alert_action\n    type: uint8_t\n"
            "    restore_value: yes" in text,
            "the alert choice must survive a restart")


def main() -> None:
    """Run both checks and print one PASS line."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args()
    run_native()
    check_profile()
    logger.info("SPOTIFY_EXTRAS=PASS rules+profile; no device writes")


if __name__ == "__main__":
    main()
