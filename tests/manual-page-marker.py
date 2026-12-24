#!/usr/bin/env python3
"""Record an actual owner-reported page switch without contacting the panel."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from loguru import logger


PAGES = ("Home", "Map", "Weather", "Settings", "Spotify")
OBSERVATIONS = ("no_flicker_seen", "flicker_seen", "not_evaluated")


def arguments() -> argparse.Namespace:
    """Require explicit owner observation, page pair and offset-aware time."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-page", choices=PAGES, required=True)
    parser.add_argument("--to-page", choices=PAGES, required=True)
    parser.add_argument("--at", required=True,
                        help="2026-11-08T22:47:33+02:00")
    parser.add_argument("--observed", choices=OBSERVATIONS, required=True)
    parser.add_argument("--note", default="")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.from_page == args.to_page or len(args.note) > 200
            or args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Different pages, <=200-char note and unused file required")
    return args


def marker(args: argparse.Namespace) -> dict:
    """Normalize the explicit manual event; never invent human acceptance."""
    if (type(args.from_page) is not str or args.from_page not in PAGES
            or type(args.to_page) is not str or args.to_page not in PAGES
            or args.from_page == args.to_page
            or type(args.observed) is not str
            or args.observed not in OBSERVATIONS
            or type(args.note) is not str or len(args.note) > 200
            or type(args.at) is not str or not 1 <= len(args.at) <= 48):
        raise ValueError("Invalid manual event fields")
    timestamp = datetime.fromisoformat(args.at.replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        raise ValueError("Manual event time must have a UTC offset")
    if timestamp.utcoffset() is None:
        raise ValueError("Manual event time has no UTC offset")
    return {
        "kind": "human_page_transition_marker",
        "source": "owner_manual_input",
        "timestamp_utc": timestamp.astimezone(timezone.utc).isoformat(),
        "from_page": args.from_page, "to_page": args.to_page,
        "observed": args.observed, "note": args.note,
        "device_contacted": False, "visual_scanout_proven_by_tool": False,
    }


def publish_marker(path: Path, report: dict) -> None:
    """Write serialized bytes exclusively with private permissions."""
    raw = (json.dumps(report, ensure_ascii=False, indent=2,
                      allow_nan=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as sink:
        sink.write(raw)
        sink.flush()
        os.fsync(sink.fileno())


def main() -> int:
    """Write a private exclusive marker only for user-provided event data."""
    args = arguments()
    try:
        report = marker(args)
        publish_marker(args.output, report)
    except (OSError, ValueError, OverflowError):
        logger.error("LCD_MANUAL_PAGE_MARKER=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_MANUAL_PAGE_MARKER=PASS source={} at={}",
                report["source"], report["timestamp_utc"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
