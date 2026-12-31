#!/usr/bin/env python3
"""Check the .483 features on a computer, without the panel or the network.

Builds tests/features-483-native.cpp with memory checks turned on and runs
it. Needs g++ and the ArduinoJson folder downloaded by any firmware build.

Usage: python tests/features-483-native.py [--arduinojson FOLDER]
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
SOURCES = ("include/usp_ai_direct_view.h", "include/usp_map_legend.h",
           "include/usp_power_fact.h", "include/usp_power_silence.h",
           "include/usp_power_phases.h")


def find_arduinojson() -> Path:
    """Return the include folder of the newest downloaded ArduinoJson."""
    found = sorted(ROOT.glob("firmware/.esphome/**/ArduinoJson.h"))
    if not found:
        raise SystemExit("ArduinoJson not found: build the firmware first")
    return found[-1].parent


def check_program(arduinojson: Path) -> None:
    """Build and run the C++ checks."""
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / "esphome").mkdir()
        (work / "esphome/components").symlink_to(ROOT / "components")
        program = work / "features"
        subprocess.run(
            ["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             f"-I{ROOT}", f"-I{ROOT / 'include'}", f"-I{work}",
             f"-isystem{arduinojson}",
             str(ROOT / "tests/features-483-native.cpp"), "-o", str(program)],
            check=True)
        result = subprocess.run([program], capture_output=True, text=True)
        logger.info(result.stdout.strip())
        if result.returncode:
            logger.error(result.stderr)
            sys.exit(1)


def check_glyphs() -> None:
    """Every letter of the new texts must exist in the 18 px screen font."""
    profile = PROFILE.read_text(encoding="utf-8")
    font = profile[profile.index("    id: usp_i18n_18\n"):]
    font = font[:font.index("    id: usp_i18n_20\n")]
    glyphs = set("".join(re.findall(r'^\s+- "(.*)"$', font, re.M)))
    for name in SOURCES:
        code = re.sub(r"//.*|/\*.*?\*/", "", (ROOT / name).read_text("utf-8"),
                      flags=0)
        text = "".join(re.findall(r'"([^"\\]*)"', code))
        missing = {symbol for symbol in text if ord(symbol) > 127} - glyphs
        if missing:
            sys.exit(f"{name}: no glyphs for {sorted(missing)}")
    logger.info("glyphs PASS")


def check_profile() -> None:
    """Safety rules of the profile that must not change by accident."""
    profile = PROFILE.read_text(encoding="utf-8")
    for name in ("web_svitlobot_enabled", "web_shelly_enabled"):
        block = profile[profile.index(f"    id: {name}\n"):][:500]
        if "restore_mode: RESTORE_DEFAULT_OFF" not in block:
            sys.exit(f"{name} must stay off until the owner turns it on")
    for name in ("web_openrouter_key", "web_deepseek_key"):
        if f"  - platform: usp_secret_text\n    id: {name}\n" not in profile:
            sys.exit(f"{name} must be a write-only field")
    logger.info("profile rules PASS")


def main() -> None:
    """Run all checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arduinojson", type=Path)
    options = parser.parse_args()
    check_glyphs()
    check_profile()
    check_program(options.arduinojson or find_arduinojson())


if __name__ == "__main__":
    main()
