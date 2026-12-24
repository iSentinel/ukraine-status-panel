#!/usr/bin/env python3
"""Attest safe .441 network log metadata without claiming LCD frame proof."""

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/review433-native-log441-20261119-1030"
TRACE = BASE / "native-info-logs-90s.json"
SCRIPT = ROOT / "tests/r43308-native-api-log441-readonly.py"
CATEGORIES = {"lcd_rgb", "touch", "dma", "watchdog", "brownout", "sht"}


def validate(data: dict) -> None:
    """Reject false version, reset or release declarations."""
    if (data.get("status") != "NATIVE_API_INFO_LOGS_CAPTURED_NOT_LCD_ACCEPTANCE"
            or data.get("start_version") != "0.115.441-dev"
            or data.get("release_go") is not False
            or data.get("ota_attempts") != 0
            or data.get("uart_opened") is not False
            or data.get("hardware_frame_confirmed") is not False
            or data.get("owner_visual_acceptance") is not False):
        raise ValueError("Network log was promoted to hardware release")
    if not 89 <= data.get("duration_seconds", -1) <= 105:
        raise ValueError("Read-only log capture has invalid duration")
    if (data.get("uptime_reset_observed") is not False
            or data.get("uptime_samples", 0) < 2
            or data.get("uptime_last", -1) < data.get("uptime_first", 0)):
        raise ValueError("Uptime reset/availability claim is invalid")


def validate_messages(data: dict) -> None:
    """Check category counts against every stored hash-only match."""
    total = data.get("total_logs_seen", -1)
    groups = data.get("category_counts")
    hashes = data.get("matched_log_metadata")
    if type(total) is not int or total < 0 or not isinstance(groups, dict):
        raise ValueError("Missing log counts")
    if set(groups) != CATEGORIES or not isinstance(hashes, list):
        raise ValueError("Unrecognized log groups")
    counter = Counter()
    for row in hashes:
        if (not re.fullmatch("[0-9a-f]{64}", row["sha256"])
                or not 0 <= row["bytes"] <= 8192
                or not set(row["categories"]).issubset(CATEGORIES)):
            raise ValueError("Unverified metadata record")
        timestamp = datetime.fromisoformat(row["time_utc"])
        if timestamp.utcoffset() != timezone.utc.utcoffset(timestamp):
            raise ValueError("Non-UTC log timestamp")
        counter.update(row["categories"])
    if total <= 200 and any(counter[key] != groups[key] for key in CATEGORIES):
        raise ValueError("Log categorization summary was changed")
    if sum(groups.values()) > total * len(CATEGORIES):
        raise ValueError("More log categories than messages")


def mutations(actual: dict) -> int:
    """Prove eleven independent tamper/no-go declarations are rejected."""
    changes = (
        ("start_version", "0.115.451-dev"),
        ("release_go", True),
        ("ota_attempts", 1),
        ("uart_opened", True),
        ("hardware_frame_confirmed", True),
        ("owner_visual_acceptance", True),
        ("duration_seconds", 4),
        ("uptime_reset_observed", True),
        ("uptime_last", -1),
        ("uptime_samples", 0),
    )
    count = 0
    for field, value in changes:
        bad = deepcopy(actual)
        bad[field] = value
        try:
            validate(bad)
        except ValueError:
            count += 1
    bad = deepcopy(actual)
    bad["category_counts"]["lcd_rgb"] += 1
    try:
        validate_messages(bad)
    except ValueError:
        count += 1
    return count


def main() -> None:
    """Bind exact collected bytes to the original read-only source."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    data = json.loads(TRACE.read_text())
    intent = json.loads((BASE / "intent.json").read_text())
    if intent["probe_script_sha256"] != sha256(SCRIPT.read_bytes()).hexdigest():
        raise ValueError("Live log script changed after observation")
    validate(data)
    validate_messages(data)
    if mutations(data) != 11:
        raise AssertionError("Log evidence mutation was not rejected")
    logger.info("R43308_NATIVE_LOG441=PASS messages={} uptime={} "
                "negative_cases=11 frame_accepted=False", data["total_logs_seen"],
                data["uptime_samples"])


if __name__ == "__main__":
    main()
