#!/usr/bin/env python3
"""Check the "Next" line, the podcast jump and the poll at the track end.

Needs g++ and ArduinoJson; set USP_ARDUINOJSON_INCLUDE to its src folder.
Nothing is sent to a device or to Spotify.
"""

import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / (
    "firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
)
JSON = os.environ.get(
    "USP_ARDUINOJSON_INCLUDE",
    str(ROOT / "firmware/.esphome/build/ukraine-status-panel"
        "/managed_components/bblanchon__arduinojson/src"))


def check_rules() -> None:
    """Build the C++ checks with the same include paths as the firmware."""
    with TemporaryDirectory(prefix="usp-spotify-next-") as folder:
        alias = Path(folder) / "esphome/components"
        alias.mkdir(parents=True)
        (alias / "usp_spotify_auth").symlink_to(
            ROOT / "components/usp_spotify_auth")
        program = Path(folder) / "check"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-I", folder,
             "-I", str(ROOT / "include"), "-isystem", JSON,
             str(ROOT / "tests/spotify-next-native.cpp"), "-o", str(program)],
            check=True, timeout=120)
        subprocess.run([str(program)], check=True, timeout=30)


def check_profile() -> None:
    """The player page uses the rules."""
    text = PROFILE.read_text(encoding="utf-8")
    for part in ("usp_spotify_next::due(", "usp_spotify_next::remember(",
                 "usp_spotify_skip::target(", "next_line.c_str()",
                 "id(spotify_side_button).execute(true);",
                 "id(spotify_side_button).execute(false);"):
        assert text.count(part) == 1, part


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_rules()
    check_profile()
    logger.info("SPOTIFY_NEXT=PASS")
