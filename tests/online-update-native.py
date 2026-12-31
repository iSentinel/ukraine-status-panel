#!/usr/bin/env python3
"""Check updates from GitHub on a computer, without the panel or the network.

Builds tests/online-update-native.cpp and runs it, checks that the screen
fonts have every letter of the new texts, and that the saved public profile
is up to date, has no private data and accepts only signed updates.
Needs g++ and Python with loguru.

Usage: python tests/online-update-native.py
"""
import argparse
import importlib.util
from pathlib import Path
import re
import subprocess
import tempfile

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware"
SOURCE = FIRMWARE / "ukraine-status-panel-features-preview-0.115.483-dev.yaml"
PUBLIC = FIRMWARE / "ukraine-status-panel-public-first-flash-0.115.483-dev.yaml"
HEADER = ROOT / "include/usp_online_update.h"


def check_rules() -> None:
    """Build and run the C++ checks."""
    with tempfile.TemporaryDirectory() as folder:
        program = Path(folder) / "online-update"
        subprocess.run(
            ["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", f"-I{ROOT / 'include'}",
             str(ROOT / "tests/online-update-native.cpp"), "-o",
             str(program)], check=True)
        subprocess.run([program], check=True)


def check_letters() -> None:
    """Every letter must exist in both fonts that show the new texts."""
    profile = PUBLIC.read_text(encoding="utf-8")
    code = re.sub(r"//.*", "", HEADER.read_text(encoding="utf-8"))
    texts = "".join(re.findall(r'"([^"\n]*)"', code))
    letters = {letter for letter in texts if ord(letter) > 127}
    for size in ("18", "20", "22"):
        font = profile.split(f"    id: usp_i18n_{size}\n", 1)[1]
        font = font.split('  - file: "gfonts', 1)[0]
        missing = letters - set("".join(re.findall(r'- "(.*)"$', font, re.M)))
        assert not missing, f"font {size}: {sorted(missing)}"


def check_profile() -> None:
    """The saved public profile must be the one the generator makes."""
    path = ROOT / "scripts/generate-public-first-flash-483.py"
    spec = importlib.util.spec_from_file_location("public_profile", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = PUBLIC.read_text(encoding="utf-8")
    assert module.generate(SOURCE) == text, "public profile is out of date"
    for needed in ("\nweb_server:\n", "\nusp_spotify_auth:\n",
                   "signed_ota_verification:", "web_weather_city_search"):
        assert needed in text, f"missing: {needed.strip()}"


def main() -> None:
    """Run all checks."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_rules()
    check_letters()
    check_profile()
    logger.info("ONLINE_UPDATE=PASS")


if __name__ == "__main__":
    main()
