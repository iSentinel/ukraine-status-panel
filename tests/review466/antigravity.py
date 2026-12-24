#!/usr/bin/env python3
"""Check Google status-line projection with synthetic data only."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
PROJECT = runpy.run_path(str(ROOT / "scripts/ai-quota466-antigravity.py"))["project"]
NOW = 1800000000
RESET = datetime.fromtimestamp(NOW + 3600, timezone.utc).isoformat()
MAP = [(0, "gemini-short", 300), (1, "gemini-weekly", 10080)]


def payload(**changes):
    """Create a synthetic event; irrelevant metadata must not be exported."""
    short = dict(remaining_fraction=0.25, reset_time=RESET,
                 reset_in_seconds=3600)
    short.update(changes)
    return {"product": "antigravity", "email": "fixture@example.invalid",
            "transcript_path": "DO_NOT_READ", "context_window": {"used": 1},
            "quota": {"gemini-short": short,
                      "gemini-weekly": {"remaining_fraction": 0.9378}}}


def positive():
    """Keep distinct windows, real fractions and no provider metadata."""
    rows = PROJECT(payload(), MAP, NOW, NOW)
    assert rows[0]["remaining_percent"] == 25
    assert abs(rows[1]["remaining_percent"] - 93.78) < 1e-8
    assert [r["provider_index"] for r in rows] == [2, 2]
    assert rows[0]["reset_at"] == NOW + 3600 and rows[1]["reset_at"] == 0
    assert all(len(r) == 6 for r in rows)
    assert "fixture" not in str(rows) and "DO_NOT_READ" not in str(rows)
    assert PROJECT(payload(remaining_fraction=0), MAP[:1], NOW, NOW)[0][
        "remaining_percent"] == 0
    assert PROJECT(payload(remaining_fraction=1), MAP[:1], NOW, NOW)[0][
        "remaining_percent"] == 100
    return 3


def negative():
    """Reject unverified amount, disabled data and ambiguous periods."""
    cases = [
        (payload(remaining_fraction=None, remaining_amount=45), MAP, NOW),
        (payload(remaining_fraction=1.01), MAP, NOW),
        (payload(remaining_fraction=-0.01), MAP, NOW),
        (payload(remaining_fraction=True), MAP, NOW),
        (payload(remaining_fraction=float("nan")), MAP, NOW),
        (payload(disabled=True), MAP, NOW),
        (payload(reset_time="2027-01-01T12:00:00"), MAP, NOW),
        (payload(reset_time=None), MAP, NOW),
        (payload(reset_in_seconds=0), MAP, NOW),
        (payload(reset_in_seconds=True), MAP, NOW),
        (payload(), [(0, "missing", 300)], NOW),
        (payload(), [(0, "gemini-short", 0)], NOW),
        (payload(), [(0, "gemini-short", 300), (0, "gemini-weekly", 10080)], NOW),
        (payload(), [(0, "gemini-short", 300), (1, "gemini-short", 300)], NOW),
        (payload(), [(2, "gemini-short", 300)], NOW),
        (payload(), MAP, NOW - 901),
        ({**payload(), "product": "gemini"}, MAP, NOW),
    ]
    for raw, mapping, observed in cases:
        try:
            PROJECT(raw, mapping, observed, NOW)
        except (ValueError, TypeError):
            continue
        raise AssertionError("invalid Antigravity input accepted")
    return len(cases)


def main():
    """Exercise the projection without reading accounts or sending requests."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("AI466_ANTIGRAVITY_NATIVE=PASS positive={} negative={} network=0",
                positive(), negative())


if __name__ == "__main__":
    main()
