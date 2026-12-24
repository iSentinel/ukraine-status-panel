#!/usr/bin/env python3
"""Verify frozen .453 design tokens and current narrow production adoption."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / ("artifacts/review433-outage-date453-20261119/"
                 "frozen-453/build-evidence.json")
CONFIG = ROOT / ("firmware/ukraine-status-panel-outage-date-safe-"
                 "preview-0.115.453-dev.yaml")
FIXTURE = ROOT / "tests/ui-design-tokens-palette-native.cpp"


def pinned() -> str:
    """Bind exact design-token headers and candidate consumer source."""
    data = json.loads(FROZEN.read_text())
    for name in ("include/usp_ui_design_tokens.h",
                 "include/usp_alert_palette_0_115_114.h"):
        path = ROOT / name
        if sha256(path.read_bytes()).hexdigest() != data["source_pins"][name]:
            raise ValueError("Frozen .453 design token source drifted")
    if sha256(CONFIG.read_bytes()).hexdigest() != data["config_sha256"]:
        raise ValueError("Frozen .453 YAML changed")
    text = CONFIG.read_text()
    usage = "usp_ui_design_tokens::WATCH_BORDER"
    if text.count(usage) != 1:
        raise ValueError("Reference UI token usage changed")
    return text


def execute() -> None:
    """Compile the real palette fixture under host ASan and UBSan."""
    with TemporaryDirectory(prefix="r43312-style453-") as name:
        binary = Path(name) / "styles"
        command = [
            shutil.which("g++") or "g++", "-std=c++17",
            "-O1", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(ROOT / "include"), str(FIXTURE), "-o", str(binary),
        ]
        subprocess.run(command, capture_output=True, check=True, timeout=65)
        result = subprocess.run(
            [str(binary)], capture_output=True, text=True, timeout=25,
        )
        if (result.returncode or
                "R43312_PALETTE_CONTRACT_NATIVE=PASS" not in result.stdout):
            raise ValueError("Pinned palette native fixture failed")


def main() -> None:
    """Keep broader UI style migration open until consumers are migrated."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    pinned()
    execute()
    logger.info("R43312_STYLE453=PARTIAL_SOURCE_PASS "
                "palettes=3 semantic_cases=6 "
                "one_trial_consumer=1 full_ui=OPEN ota=0")


if __name__ == "__main__":
    main()
