#!/usr/bin/env python3
"""Save a human-reported LCD flicker timestamp; do not contact the panel."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from loguru import logger


def event_datetime(at: str | None, now: bool) -> datetime:
    """Require an offset-aware time or an explicit immediate marker."""
    if type(now) is not bool or (now and at is not None):
        raise ValueError("Select exactly one event time mode")
    if now:
        return datetime.now(timezone.utc)
    if type(at) is not str or not 1 <= len(at) <= 48:
        raise ValueError("Invalid event timestamp")
    timestamp = datetime.fromisoformat(at.replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        raise ValueError("Event time must include an explicit UTC offset")
    return timestamp.astimezone(timezone.utc)


def parse_args() -> argparse.Namespace:
    """Require a fresh output path and an unambiguous event time."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--now", action="store_true")
    group.add_argument("--at", help="2026-11-06T17:20:11+02:00")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--note", default="", help="Short visual context")
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("output must be a new file in an existing directory")
    if len(args.note) > 200:
        parser.error("--note must be at most 200 characters")
    return args


def marker_record(at: str | None, now: bool, note: str) -> dict:
    """Construct an explicit human marker, never a software detection."""
    if type(note) is not str or len(note) > 200:
        raise ValueError("Invalid marker note")
    event = event_datetime(at, now)
    return {
        "kind": "human_visual_flicker_marker",
        "timestamp_utc": event.isoformat(),
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "human_manual",
        "flicker_observed": True,
        "note": note,
        "device_contacted": False,
    }


def publish_marker(path: Path, record: dict) -> None:
    """Create a private marker without overwriting existing evidence."""
    raw = (json.dumps(record, ensure_ascii=False, indent=2,
                      allow_nan=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as sink:
        sink.write(raw)
        sink.flush()
        os.fsync(sink.fileno())


def main() -> int:
    """Store a new marker without accessing firmware or runtime APIs."""
    args = parse_args()
    try:
        record = marker_record(args.at, args.now, args.note)
        publish_marker(args.output, record)
    except (OSError, ValueError, OverflowError):
        logger.error("LCD_VISUAL_MARKER=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_VISUAL_MARKER_SAVED=PASS at={}",
                record["timestamp_utc"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
