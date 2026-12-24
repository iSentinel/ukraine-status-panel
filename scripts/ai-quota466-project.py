#!/usr/bin/env python3
"""Convert captured Codex / Claude quota windows into .466 API arguments."""

import argparse
import json
import math
import os
from pathlib import Path
import time

from loguru import logger


def require(condition, reason):
    """Reject malformed or ambiguous source values without logging them."""
    if not condition:
        raise ValueError(reason)


def select_codex(raw, pool):
    """Select a single explicit Codex pool, not a sum of subscriptions."""
    require(isinstance(raw, dict), "source")
    result = raw.get("result", raw)
    require(isinstance(result, dict), "result")
    pools = result.get("rateLimitsByLimitId")
    if pools is not None:
        require(isinstance(pools, dict) and pools, "pool map")
        if pool is None:
            require(len(pools) == 1, "choose a pool")
            pool = next(iter(pools))
        selected = pools.get(pool)
    else:
        selected = result.get("rateLimits")
        if pool is not None:
            require(isinstance(selected, dict)
                    and selected.get("limitId") == pool, "pool mismatch")
    require(isinstance(selected, dict), "missing pool")
    return [selected.get("primary"), selected.get("secondary")]


def quota_row(provider, slot, used, duration, reset, observed, now):
    """Validate one percentage window for the signed Native API fields."""
    require(type(used) in (int, float) and math.isfinite(used)
            and 0 <= used <= 100, "percentage")
    require(type(duration) is int and 0 < duration <= 527040, "duration")
    require(type(observed) is int and 0 < observed <= 2147483647
            and now - 900 <= observed <= now + 30, "observation time")
    reset = 0 if reset is None else reset
    require(type(reset) is int and 0 <= reset <= 2147483647, "reset")
    require(reset == 0 or observed <= reset <= observed + duration * 60 + 300,
            "reset horizon")
    return {"provider_index": provider, "window_index": slot,
            "remaining_percent": 100.0 - used, "observed_at": observed,
            "reset_at": reset, "window_minutes": duration}


def project(raw, provider, observed, now, pool=None):
    """Project only independently reported windows, skipping absent values."""
    require(provider in ("codex", "claude"), "provider")
    if provider == "codex":
        windows = select_codex(raw, pool)
        names = ("usedPercent", "resetsAt")
        durations = (None, None)
    else:
        require(pool is None and isinstance(raw, dict), "claude source")
        rate = raw.get("rate_limits")
        require(isinstance(rate, dict), "missing rate limits")
        windows = [rate.get("five_hour"), rate.get("seven_day")]
        names = ("used_percentage", "resets_at")
        durations = (300, 10080)
    rows = []
    for index, window in enumerate(windows):
        if window is None:
            continue
        require(isinstance(window, dict), "window")
        if window.get(names[0]) is None:
            continue
        duration = durations[index] if provider == "claude" else window.get(
            "windowDurationMins")
        rows.append(quota_row(int(provider == "claude"), index,
                              window[names[0]], duration, window.get(names[1]),
                              observed, now))
    require(bool(rows), "no supported windows")
    return rows


def main():
    """Export a private argument file; never connect to the provider or panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("codex", "claude"), required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--observed-at", type=int, required=True)
    parser.add_argument("--pool")
    args = parser.parse_args()
    try:
        require(args.input.stat().st_size <= 128 * 1024, "input size")
        raw = json.loads(args.input.read_text())
        rows = project(raw, args.provider, args.observed_at, int(time.time()),
                       args.pool)
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(rows, stream, indent=2)
            stream.write("\n")
    except (ValueError, TypeError, OSError, OverflowError):
        logger.error("AI466_PROJECT=FAIL; no panel call")
        return 1
    logger.info("AI466_PROJECT=PASS windows={} network=0", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
