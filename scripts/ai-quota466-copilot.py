#!/usr/bin/env python3
"""Project verified Copilot quota or monthly billing samples to .466."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import runpy
import time

from loguru import logger


ROOT = Path(__file__).resolve().parent
BASE = runpy.run_path(str(ROOT / "ai-quota466-project.py"))
SENDER = runpy.run_path(str(ROOT / "ai-quota466-send.py"))
require = BASE["require"]


def numeric(value, minimum=0):
    """Validate a bounded, finite numeric value, excluding booleans."""
    return (type(value) in (int, float) and minimum <= value <= 1e12
            and math.isfinite(value))


def month_window(observed):
    """Use actual UTC month length, including leap years."""
    first = datetime.fromtimestamp(observed, timezone.utc).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0)
    next_month = first.replace(year=first.year + (first.month == 12),
                               month=first.month % 12 + 1)
    return first, int(next_month.timestamp()), int(
        (next_month - first).total_seconds() / 60)


def sdk_project(raw, observed, now):
    """Use reported percentage of one finite SDK account quota."""
    require(isinstance(raw, dict), "source")
    data = raw.get("result", raw)
    require(isinstance(data, dict), "result")
    pools = data.get("quotaSnapshots")
    require(isinstance(pools, dict), "quota map")
    item = pools.get("premium_interactions")
    require(isinstance(item, dict), "premium quota")
    entitlement, used = item.get("entitlementRequests"), item.get("usedRequests")
    require(numeric(entitlement, 0.000001) and numeric(used), "finite quota")
    remaining = item.get("remainingPercentage")
    require(numeric(remaining) and remaining <= 100, "reported percent")
    expected = max(0, 100 * (1 - used / entitlement))
    require(abs(expected - remaining) <= 1, "quota mismatch")
    first, reset, duration = month_window(observed)
    date = item.get("resetDate")
    require(isinstance(date, str) and len(date) <= 40, "reset date")
    dt = datetime.fromisoformat(date.replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "reset timezone")
    require(int(dt.timestamp()) == reset, "not confirmed monthly reset")
    return SENDER["validate_rows"]([
        BASE["quota_row"](3, 0, 100 - remaining, duration, reset, observed, now)
    ], now)


def billing_total(raw, username, first):
    """Reject unrelated or partial periods and sum only documented credit rows."""
    require(isinstance(raw, dict), "report")
    require(isinstance(raw.get("user"), str)
            and raw["user"].lower() == username.lower(), "account")
    require("organization" not in raw and "enterprise" not in raw, "scope")
    period = raw.get("timePeriod")
    require(isinstance(period, dict) and set(period) == {"year", "month"}
            and type(period["year"]) is int and type(period["month"]) is int
            and period["year"] == first.year and period["month"] == first.month,
            "monthly period")
    items = raw.get("usageItems")
    require(isinstance(items, list) and 1 <= len(items) <= 1000, "usage rows")
    seen = set()
    total = 0
    for item in items:
        require(isinstance(item, dict), "usage row")
        require(item.get("product") == "Copilot AI Credits"
                and item.get("sku") == "AI Credit"
                and item.get("unitType") == "ai-credits", "billing units")
        model = item.get("model")
        require(isinstance(model, str) and model and model not in seen,
                "ambiguous duplicate model")
        gross = item.get("grossQuantity")
        require(numeric(gross), "gross quantity")
        seen.add(model)
        total += gross
    require(numeric(total), "total")
    return total


def billing_project(raw, username, allowance, observed, now):
    """Use the separately confirmed current month's total included credits."""
    require(isinstance(username, str) and bool(username), "account")
    require(numeric(allowance, 0.000001), "verified allowance")
    first, reset, duration = month_window(observed)
    total = billing_total(raw, username, first)
    used = min(100, 100 * total / allowance)
    return SENDER["validate_rows"]([
        BASE["quota_row"](3, 0, used, duration, reset, observed, now)
    ], now)


def main():
    """Read bounded captures and write private numeric arguments only."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("sdk", "billing"), required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--observed-at", type=int, required=True)
    parser.add_argument("--username")
    parser.add_argument("--confirmed-allowance", type=float)
    args = parser.parse_args()
    try:
        with args.input.open("rb") as stream:
            raw = stream.read(262145)
        require(len(raw) <= 262144, "input size")
        parsed = json.loads(raw, object_pairs_hook=SENDER["unique_object"])
        now = int(time.time())
        if args.source == "sdk":
            rows = sdk_project(parsed, args.observed_at, now)
        else:
            rows = billing_project(parsed, args.username,
                                   args.confirmed_allowance, args.observed_at, now)
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(rows, stream, indent=2)
            stream.write("\n")
    except (ValueError, TypeError, OSError, OverflowError):
        logger.error("AI466_COPILOT=FAIL; no network call")
        return 1
    logger.info("AI466_COPILOT=PASS windows={} network=0", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
