#!/usr/bin/env python3
"""Create isolated .459 reproducible Web UI from exact private .458."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ota_release_contract import ensure_private_profile


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / ("firmware/ukraine-status-panel-room-palette-"
                 "pilot-preview-0.115.458-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-web-repro-"
                 "preview-0.115.459-dev.yaml")
FORK = ROOT / "migrations/r43310-web459/components/web_server"
UPSTREAM = Path("/opt/esphome-2026.11.0/lib/python3.13/"
                "site-packages/esphome/components/web_server")
PARENT_SHA = "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a"


def replace_one(text: str, source: str, target: str) -> str:
    """Fail if a reviewed insertion anchor changes or becomes ambiguous."""
    if text.count(source) != 1:
        raise ValueError("Deterministic Web UI preview anchor drift")
    return text.replace(source, target)


def copy_upstream() -> None:
    """Copy the complete upstream component with one intentional gzip fix."""
    if FORK.exists() or not UPSTREAM.is_dir():
        raise ValueError("Web server fork exists or upstream package missing")
    files = sorted(path for path in UPSTREAM.iterdir() if path.is_file())
    if len(files) != 8:
        raise ValueError("Unexpected ESPHome 2026.11 web_server file count")
    FORK.mkdir(parents=True)
    for path in files:
        shutil.copyfile(path, FORK / path.name)
    init = FORK / "__init__.py"
    code = init.read_text()
    code = replace_one(code, "gzip.compress(content_encoded)",
                       "gzip.compress(content_encoded, mtime=0)")
    init.write_text(code)


def derive() -> str:
    """Retain all firmware behavior and route Web CSS/JS through stable gzip."""
    if sha256(PARENT.read_bytes()).hexdigest() != PARENT_SHA:
        raise ValueError("Frozen full-build .458 YAML source changed")
    text = PARENT.read_text()
    replacements = (
        ('  firmware_version: "0.115.458-dev"',
         '  firmware_version: "0.115.459-dev"'),
        ("  build_path: .esphome/build/usp-room-palette-pilot-preview-0-115-458",
         "  build_path: .esphome/build/usp-web-repro-preview-0-115-459"),
        ("    components: [usp_outage]\n",
         "    components: [usp_outage]\n"
         "  - source:\n"
         "      type: local\n"
         "      path: ../migrations/r43310-web459/components\n"
         "    components: [web_server]\n"),
    )
    for before, after in replacements:
        text = replace_one(text, before, after)
    ensure_private_profile(TARGET, text)
    return text


def main() -> None:
    """Generate a new offline-only profile; no build, OTA or runtime updates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    if args.output.resolve() != TARGET or TARGET.exists() or FORK.exists():
        parser.error("Refuse to overwrite existing .459 source or Web fork")
    text = derive()
    copy_upstream()
    with os.fdopen(os.open(TARGET, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as stream:
        stream.write(text)
    logger.info("R43310_WEB459_SOURCE=PASS yaml_sha256={} "
                "web_py_sha256={} ota=0",
                sha256(TARGET.read_bytes()).hexdigest(),
                sha256((FORK / "__init__.py").read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
