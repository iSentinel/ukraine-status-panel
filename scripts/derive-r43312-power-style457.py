#!/usr/bin/env python3
"""Derive isolated .457 Power style pilot from the exact .456 source."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ota_release_contract import ensure_private_profile


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ("firmware/ukraine-status-panel-power-view-"
               "full-preview-0.115.456-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-power-style-"
                 "pilot-preview-0.115.457-dev.yaml")
BASE_SHA = "feedcbe7ec1765d96dd0ce291b1a39b697fcdd7ff968aaf8c2009a9412398998"


def change(text: str, old: str, new: str) -> str:
    """Keep the isolated parent diff deterministic and unambiguous."""
    if text.count(old) != 1:
        raise ValueError("Power style parent source anchor drifted")
    return text.replace(old, new)


def derived() -> str:
    """Update only source identity, private build path and two include files."""
    if sha256(BASE.read_bytes()).hexdigest() != BASE_SHA:
        raise ValueError("Frozen .456 staging YAML changed")
    text = BASE.read_text()
    text = change(text, '  firmware_version: "0.115.456-dev"',
                  '  firmware_version: "0.115.457-dev"')
    text = change(
        text, "  build_path: .esphome/build/usp-power-view-full-preview-0-115-456",
        "  build_path: .esphome/build/usp-power-style-pilot-preview-0-115-457",
    )
    text = change(
        text, "    - include/usp_power_atomic_text456.h\n",
        "    - include/usp_ui_power_quality_palette457.h\n"
        "    - include/usp_power_atomic_text457.h\n",
    )
    namespace = "usp_power_atomic_text456::"
    if text.count(namespace) != 8:
        raise ValueError("Expected exactly eight Power helper consumers")
    text = text.replace(namespace, "usp_power_atomic_text457::")
    ensure_private_profile(TARGET, text)
    return text


def main() -> None:
    """Create one non-production candidate without compiling or installing."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    if args.output.resolve() != TARGET or TARGET.exists():
        parser.error("Target must be a new exact .457 staging YAML")
    text = derived()
    with os.fdopen(os.open(TARGET, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as stream:
        stream.write(text)
    logger.info("R43312_STYLE457_SOURCE_ONLY=PASS sha256={} "
                "ota=0", sha256(TARGET.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
