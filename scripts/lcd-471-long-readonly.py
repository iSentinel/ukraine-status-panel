#!/usr/bin/env python3
"""One bounded 600s .471 RGB Native API observation, without device actions."""

import argparse
import asyncio
from hashlib import file_digest
from pathlib import Path
import runpy
import sys

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / ("artifacts/ai-quota466-20261123/"
                "hidden471-chat-072134/frozen-471/firmware.ota.bin")
HASH = "818ab166abb5fa47020f616a14e30db0afe3154dd5e012741d6535ad35285422"
CONFIG = ROOT / "firmware/ukraine-status-panel-ai-hidden-preview-0.115.471-dev.yaml"


def arguments(argv=None):
    """Require the exact image, profile, window and an exclusive output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--duration", type=int, default=600)
    parser.add_argument("--interval", type=int, default=5)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if not 600 <= args.duration <= 660 or args.interval != 5:
        parser.error("Requires 600..660 seconds, fixed 5s sampling")
    if args.config.resolve() != CONFIG.resolve() or args.expected_version != "0.115.471-dev":
        parser.error("Only the exact .471 candidate profile is permitted")
    if not args.address.strip() or args.address != "192.0.2.209":
        parser.error("Unexpected device address")
    if (args.output.exists() or args.output.is_symlink()
            or not args.output.parent.is_dir()
            or args.output.parent.is_symlink()):
        parser.error("Output must be new in an existing real directory")
    if not IMAGE.is_file():
        parser.error("Frozen image unavailable")
    with IMAGE.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != HASH:
            parser.error("Exact frozen image hash mismatch")
    return args


def main():
    """Reuse the approved read-only sample machinery with an explicit bound."""
    args = arguments()
    sys.path.insert(0, str(ROOT / "tests"))
    sampler = runpy.run_path(str(ROOT / "tests/lcd-postota-passive-health.py"))
    logger.info("LCD_LONG471_START version={} seconds={} services=0",
                args.expected_version, args.duration)
    asyncio.run(sampler["observe"](args))
    logger.info("LCD_LONG471_COMPLETE output={}", args.output)


if __name__ == "__main__":
    main()
