#!/usr/bin/env python3
"""Check the outage warning and the "What is new" window on a computer.

Builds and runs the C++ checks of both headers, then makes sure that the
profile uses them. Needs g++. No panel or network is used.
"""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / ("firmware/ukraine-status-panel-features-"
                  "preview-0.115.483-dev.yaml")
PROGRAMS = ("outage-warning-native", "whats-new-native")
WIRING = (
    "- include/usp_outage_warning.h",
    "- include/usp_whats_new.h",
    "- script.execute: outage_warning_tick",
    "- script.execute: whats_new_tick",
    "warning::next_start(view, minute,",
    "id(whats_new_seen) = usp_whats_new::NEWS_ID;",
)


def run_checks(name: str) -> None:
    """Compile and run one C++ file with memory checks."""
    with TemporaryDirectory(prefix="usp-notices-") as directory:
        program = Path(directory) / name
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             "-I", str(ROOT / "include"), str(ROOT / f"tests/{name}.cpp"),
             "-o", str(program)],
            check=True)
        subprocess.run([str(program)], check=True)


def check_wiring() -> None:
    """The profile must call the rules; otherwise they do nothing."""
    profile = PROFILE.read_text(encoding="utf-8")
    missing = [text for text in WIRING if text not in profile]
    if missing:
        raise SystemExit(f"Not connected in the profile: {missing}")


def check_glyphs() -> None:
    """Every letter of both windows must exist in their screen font."""
    profile = PROFILE.read_text(encoding="utf-8")
    font = profile[profile.index("    id: usp_i18n_28\n"):]
    font = font[:font.index("\n  - file:")]
    glyphs = set("".join(re.findall(r"^\s+- [\"'](.*)[\"']$", font, re.M)))
    for name in ("usp_whats_new.h", "usp_outage_warning.h"):
        lines = (ROOT / "include" / name).read_text(encoding="utf-8").splitlines()
        # The melody is played, not shown.
        code = "\n".join(line.split("//")[0] for line in lines
                         if not line.startswith("#") and "MELODY" not in line)
        texts = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', code))
        missing = set(texts.replace("\\n", "").replace('\\"', '"')) - glyphs
        if missing:
            raise SystemExit(f"{name}: not in the screen font: {sorted(missing)}")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    for program_name in PROGRAMS:
        run_checks(program_name)
    check_wiring()
    check_glyphs()
    logger.info("PANEL_NOTICES=PASS")
