#!/usr/bin/env python3
"""Offline reference contract for a future Tryvoha adapter; not runtime code."""

import argparse
from datetime import datetime, timezone
import re

from loguru import logger


CITY, OBLAST = 31, 14
LEVELS = frozenset(("red", "yellow"))
ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def parse_time(text):
    """Only accept precise UTC timestamps, not untrusted local time."""
    if type(text) is not str or not ISO_UTC.fullmatch(text):
        raise ValueError("Invalid UTC timestamp")
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def parse_row(row):
    """Validate each row and map Kyiv city and oblast independently."""
    if type(row) is not dict:
        raise ValueError("Alert row must be an object")
    slug, kind, level = row.get("slug"), row.get("type"), row.get("level")
    if (type(slug) is not str or not slug or type(kind) is not str
            or type(level) is not str or level not in LEVELS):
        raise ValueError("Invalid slug or level")
    # This fixture model knows only the explicitly documented Kyiv IDs.
    if kind == "state":
        mapped = {"kyiv": CITY, "kyivska": OBLAST}
        if slug not in mapped:
            raise ValueError("Unverified oblast/city slug")
        return mapped[slug], level
    if kind != "district":
        raise ValueError("Unverified district/community type")
    if row.get("oblast_slug") != "kyivska" or slug != "brovarskii-raion":
        raise ValueError("Unverified district or parent slug")
    return OBLAST, level


def status(levels):
    """Keep mixed warnings rather than silently promoting to all-clear."""
    if len(levels) == 0:
        return "unknown"  # Missing is not a verified all-clear.
    return "mixed" if len(levels) > 1 else next(iter(levels))


def parse_snapshot(payload, now):
    """Reject stale or malformed responses atomically."""
    if type(payload) is not dict:
        raise ValueError("Snapshot must be an object")
    age = (now - parse_time(payload.get("updated_at"))).total_seconds()
    if not -30 <= age <= 180:
        raise ValueError("Snapshot is stale or future-dated")
    rows, active = payload.get("alerts"), payload.get("active")
    if type(rows) is not list or len(rows) > 300:
        raise ValueError("Invalid alert array")
    if type(active) is not int or active < 0:
        raise ValueError("Invalid active metadata")
    if (active == 0 and rows) or (active > 0 and not rows):
        raise ValueError("Contradictory or partial alert envelope")
    found = {CITY: set(), OBLAST: set()}
    for item in rows:
        region, level = parse_row(item)
        if region is not None:
            found[region].add(level)
    return {region: status(levels) for region, levels in found.items()}


def example(rows, *, offset=0, active=None):
    """Construct a wholly synthetic official-shaped response."""
    from datetime import timedelta
    ts = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)
    updated = ts + timedelta(seconds=offset)
    return {
        "updated_at": updated.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "active": len(rows) if active is None else active,
        "alerts": rows,
    }


def row(slug, kind, level, parent=None):
    """Return a synthetic row, never a network observation."""
    result = {"slug": slug, "type": kind, "level": level}
    if parent is not None:
        result["oblast_slug"] = parent
    return result


def positive_cases(now):
    """Verify independent city/oblast states and full fresh all-clear."""
    city = row("kyiv", "state", "red")
    oblast = row("kyivska", "state", "yellow")
    district = row("brovarskii-raion", "district", "yellow", "kyivska")
    cases = [
        ([city], {CITY: "red", OBLAST: "unknown"}),
        ([oblast], {CITY: "unknown", OBLAST: "yellow"}),
        ([district], {CITY: "unknown", OBLAST: "yellow"}),
        ([city, oblast], {CITY: "red", OBLAST: "yellow"}),
        ([district, oblast], {CITY: "unknown", OBLAST: "yellow"}),
        ([], {CITY: "unknown", OBLAST: "unknown"}),
        ([district, row("kyivska", "state", "red")],
         {CITY: "unknown", OBLAST: "mixed"}),
    ]
    for records, expected in cases:
        assert parse_snapshot(example(records), now) == expected
    # API documentation abbreviates active=43 to one row.
    assert parse_snapshot(example([city], active=43), now) == {
        CITY: "red", OBLAST: "unknown"}
    return city, district, len(cases) + 1


def negative_cases(now, city, district):
    """Never overwrite a last-known snapshot with invalid data."""
    bad = [
        example([city], offset=-181), example([city], offset=31),
        example([city], active=0),
        example([row("kyiv", "state", "unknown")]),
        example([row("x", "district", "red")]),
        example([city, "malformed"]),
        {"active": 0, "alerts": []},
        example([]) | {"updated_at": "invalid"},
        example([]) | {"alerts": "invalid"},
        example([]) | {"active": True},
        example([district], active=-1),
        example([], active=2),
        example([row("kyiv", "state", ["red"])]),
        example([row("kyiv", "state", 1)]),
        example([row("kyiv", None, "red")]),
        example([]) | {"updated_at": "2026-02-31T12:00:00Z"},
        example([city]) | {"alerts": [city] * 301, "active": 301},
        example([row("unverified-oblast", "state", "red")]),
        example([row("unverified-city", "state", "yellow")]),
        example([row("unverified-raion", "district", "red", "kyivska")]),
        example([row("brovarskii-raion", "district", "red", "other")]),
        example([row("unverified-hromada", "community", "yellow", "kyivska")]),
        example([city], active="43"),
    ]
    previous = {CITY: "red", OBLAST: "yellow"}
    for payload in bad:
        result = previous
        try:
            result = parse_snapshot(payload, now)
        except ValueError:
            pass
        assert result == previous, "Invalid snapshot replaced prior state"
    return len(bad)


def main():
    """Test a reference model, not the installed device firmware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    now = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)
    city, district, positives = positive_cases(now)
    negatives = negative_cases(now, city, district)
    logger.info("TRYVOHA_REFERENCE=PASS positive={} negative={} offline",
                positives, negatives)


if __name__ == "__main__":
    main()
