#!/usr/bin/env python3
"""Derive isolated source-only .456 Power screen from approved .455 staging."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ota_release_contract import ensure_private_profile


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ("firmware/ukraine-status-panel-power-view-home-"
               "preview-0.115.455-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-power-view-"
                 "full-preview-0.115.456-dev.yaml")
BASE_PIN = "64407f48ab00391ffa0909f1122cdd6f45e95c3a1c90259ce96c67cf49fd580a"
TEMPLATE = ROOT / "migrations/r43305-power-view456/power-script.yaml.inc"


def exact(text: str, source: str, target: str) -> str:
    """Reject ambiguous migration anchors or a drifted previous stage."""
    if text.count(source) != 1:
        raise ValueError("Source-only Power migration anchor changed")
    return text.replace(source, target)


def derived() -> str:
    """Replace only Power page, component overlay, version and one include."""
    if sha256(BASE.read_bytes()).hexdigest() != BASE_PIN:
        raise ValueError("Home .455 preview changed")
    text = BASE.read_text()
    text = exact(text, '  firmware_version: "0.115.455-dev"',
                 '  firmware_version: "0.115.456-dev"')
    text = exact(
        text, '  build_path: .esphome/build/usp-power-view-home-preview-0-115-455',
        '  build_path: .esphome/build/usp-power-view-full-preview-0-115-456')
    text = exact(
        text, '      path: ../migrations/r43305-power-view/components',
        '      path: ../migrations/r43305-power-view456/components')
    text = exact(text, '    - include/usp_power_timeline.h\n',
                 '    - include/usp_power_timeline.h\n'
                 '    - include/usp_power_atomic_text456.h\n')
    start = text.index("  - id: refresh_outage_ui\n")
    end = text.index("  - id: refresh_history_ui\n", start)
    replacement = TEMPLATE.read_text()
    if replacement.count("power_view_frame()") != 1:
        raise ValueError("Power view template must read one atomic frame")
    text = text[:start] + replacement + text[end:]
    ensure_private_profile(TARGET, text)
    return text


def main() -> None:
    """Generate a new staging file without compile, OTA or production changes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    if args.output.resolve() != TARGET or TARGET.exists():
        parser.error("Source-only .456 target must be new")
    source = derived()
    with os.fdopen(os.open(TARGET, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as stream:
        stream.write(source)
    logger.info("R43305_FULL456_SOURCE_ONLY=PASS sha256={} "
                "ota=0", sha256(TARGET.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
