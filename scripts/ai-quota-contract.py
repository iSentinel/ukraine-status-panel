#!/usr/bin/env python3
"""Offline validation of normalized AI quota windows; no provider access."""

import argparse
import json
import math
from pathlib import Path
import re
import time

from loguru import logger


FIELDS = frozenset({
    "provider", "service", "scope", "account_alias", "pool_id",
    "model_group", "metric", "unit", "used", "remaining", "capacity",
    "observed_at", "reset_at", "source", "confidence", "state",
})
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,63}")
SCOPES = {"subscription", "project", "key", "team", "local"}
SOURCES = {"official_api", "official_cli", "status_line", "manual",
           "local_telemetry"}
STATES = {"disabled", "unsupported", "auth_required", "available",
          "stale", "error", "exhausted", "reset_pending", "estimated",
          "unlimited"}
LIVE = {"available", "exhausted", "estimated", "unlimited"}
MISSING = {"disabled", "unsupported", "auth_required", "error", "unlimited"}
UNITS = {"percentage": {"percent"}, "requests": {"requests"},
         "tokens": {"tokens"}, "credits": {"credits"}}


def require(condition, reason):
    """Reject data without echoing any input values."""
    if not condition:
        raise ValueError(reason)


def identifier(value):
    """Allow bounded local identifiers rather than arbitrary metadata."""
    return isinstance(value, str) and ID.fullmatch(value) is not None


def number(value):
    """Allow null or finite nonnegative numbers, never booleans."""
    return value is None or (
        type(value) in (int, float) and 0 <= value <= 1e15
        and math.isfinite(value)
    )


def validate_identity(row):
    """Enforce the allowlisted record shape and identity fields."""
    require(isinstance(row, dict) and set(row) == FIELDS, "record fields")
    for key in ("provider", "service", "account_alias", "pool_id"):
        require(identifier(row[key]), "identifier")
    require(row["model_group"] is None or identifier(row["model_group"]),
            "model group")
    require(row["scope"] in SCOPES, "scope")
    require(row["source"] in SOURCES, "source")
    require(row["confidence"] in {"reported", "estimated"}, "confidence")
    require(row["state"] in STATES, "state")
    if row["source"] in {"manual", "local_telemetry"}:
        require(row["confidence"] != "reported", "unverified source")


def validate_amounts(row):
    """Check units and consistency without synthesizing a denominator."""
    metric, unit = row["metric"], row["unit"]
    if metric == "currency":
        require(isinstance(unit, str) and re.fullmatch(r"[A-Z]{3}", unit),
                "currency unit")
    else:
        require(metric in UNITS and unit in UNITS[metric], "metric unit")
    used, remaining, capacity = (row[key] for key in
                                 ("used", "remaining", "capacity"))
    require(all(number(v) for v in (used, remaining, capacity)), "amount")
    if metric == "percentage":
        require(capacity in (None, 100), "percentage capacity")
        require(all(v is None or v <= 100 for v in (used, remaining)),
                "percentage range")
    if capacity is not None:
        require(capacity > 0, "zero capacity")
        if remaining is not None:
            require(remaining <= capacity, "remaining exceeds capacity")
        # Over-budget usage is legal; do not invent a negative balance.
        if used is not None and remaining is not None and used <= capacity:
            require(math.isclose(used + remaining, capacity,
                                 rel_tol=1e-6, abs_tol=0.11), "amount sum")
    if row["state"] in MISSING:
        require(used is None and remaining is None and capacity is None,
                "unavailable or unlimited amounts")
    if row["state"] in LIVE - {"unlimited"}:
        require(used is not None or remaining is not None, "missing amounts")
    if row["state"] == "exhausted":
        require(remaining == 0, "exhausted remaining")


def timestamp(value):
    """Accept integer Unix seconds only, with a bounded horizon."""
    return type(value) is int and 0 < value <= 4_102_444_800


def validate_time(row, now):
    """Reject impossible times and prevent old observations appearing fresh."""
    observed, reset = row["observed_at"], row["reset_at"]
    require(timestamp(observed) and observed <= now + 30, "observation time")
    require(reset is None or timestamp(reset), "reset time")
    require(reset is None or reset <= observed + 366 * 86400, "reset horizon")


def effective_state(row, now, ttl):
    """A passed reset never means a provider reported a replenished quota."""
    state = row["state"]
    if state not in LIVE:
        return state
    if row["reset_at"] is not None and now >= row["reset_at"]:
        return "reset_pending"
    if now - row["observed_at"] > ttl:
        return "stale"
    if row["confidence"] == "estimated" and state != "unlimited":
        return "estimated"
    return state


def validate_packet(packet, now, ttl=900):
    """Validate all windows atomically and expose only approved fields."""
    require(type(now) is int and 0 < ttl <= 86400, "clock or ttl")
    require(isinstance(packet, dict) and set(packet) == {"schema", "windows"},
            "packet fields")
    require(type(packet["schema"]) is int and packet["schema"] == 1, "schema")
    windows = packet["windows"]
    require(isinstance(windows, list) and len(windows) <= 64, "window count")
    result, seen = [], set()
    for row in windows:
        validate_identity(row)
        validate_amounts(row)
        validate_time(row, now)
        key = tuple(row[k] for k in ("provider", "service", "scope",
                                     "account_alias", "pool_id",
                                     "model_group", "metric", "unit"))
        require(key not in seen, "duplicate window")
        seen.add(key)
        result.append(dict(row, state=effective_state(row, now, ttl)))
    return {"schema": 1, "windows": result}


def main():
    """Validate a local fixture, logging only a non-sensitive result count."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--now", type=int, default=int(time.time()))
    parser.add_argument("--ttl", type=int, default=900)
    args = parser.parse_args()
    try:
        require(args.input.stat().st_size <= 128 * 1024, "packet size")
        packet = json.loads(args.input.read_text())
        result = validate_packet(packet, args.now, args.ttl)
    except (ValueError, TypeError, OSError, OverflowError):
        logger.error("AI_QUOTA_CONTRACT=FAIL")
        return 1
    logger.info("AI_QUOTA_CONTRACT=PASS windows={}", len(result["windows"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
