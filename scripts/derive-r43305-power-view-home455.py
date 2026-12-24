#!/usr/bin/env python3
"""Stage a Home-only atomic Power preview without editing frozen releases."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ota_release_contract import ensure_private_profile


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ("firmware/ukraine-status-panel-outage-date-"
               "production-preview-0.115.454-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-power-view-"
                 "home-preview-0.115.455-dev.yaml")
BASE_SHA = "34f175478fb45a0b3b51ecacec5f4513b094bcdd6728edad9ac42c20ec81ed44"


def replace_once(text: str, old: str, new: str) -> str:
    """Reject ambiguous config/build paths and component selections."""
    if text.count(old) != 1:
        raise ValueError("R43305 exact source anchor not unique")
    return text.replace(old, new)


def home_script() -> str:
    """Read the reviewed atomic Home renderer from an isolated template."""
    source = ROOT / "migrations/r43305-power-view/home-script.yaml.inc"
    text = source.read_text()
    if text.count("power_view_frame()") != 1:
        raise ValueError("Home atomic view template changed")
    return text




def derived() -> str:
    """Change three exact build/interface areas, never flash a live panel."""
    if sha256(BASE.read_bytes()).hexdigest() != BASE_SHA:
        raise ValueError("Parent source-only .454 profile changed")
    text = BASE.read_text()
    text = replace_once(text, '  firmware_version: "0.115.454-dev"',
                        '  firmware_version: "0.115.455-dev"')
    text = replace_once(
        text, '  build_path: .esphome/build/usp-outage-date-production-preview-0-115-454',
        '  build_path: .esphome/build/usp-power-view-home-preview-0-115-455')
    text = replace_once(
        text, '      path: ../migrations/outage-date453/components',
        '      path: ../migrations/r43305-power-view/components')
    start = text.index("  - id: refresh_dashboard_outage_ui\n")
    end = text.index("  - id: refresh_dashboard_history_ui\n", start)
    text = text[:start] + home_script() + text[end:]
    ensure_private_profile(TARGET, text)
    return text


def main() -> None:
    """Create one isolated YAML; requires separate full build and approval."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    if args.output.resolve() != TARGET or TARGET.exists():
        parser.error("Target must be a new exact .455 staging YAML")
    text = derived()
    with os.fdopen(os.open(TARGET, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as output:
        output.write(text)
    logger.info("R43305_HOME455_STAGE=SOURCE_ONLY sha256={} "
                "release=NO_GO ota=0", sha256(TARGET.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
