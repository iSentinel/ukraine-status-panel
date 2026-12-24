#!/usr/bin/env python3
"""Check bounded Tryvoha JSON envelopes offline, not a firmware parser."""

import argparse
from datetime import datetime
import json
import math
import re

from loguru import logger


MAX_BYTES = 96 * 1024
MAX_ROWS = 300
UTC_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def unique_pairs(items):
    """Reject ambiguous duplicate keys at every nesting level."""
    values = {}
    for key, value in items:
        if key in values:
            raise ValueError("Duplicate JSON key")
        values[key] = value
    return values


def reject_constant(value):
    """Reject NaN and Infinity, which JSON does not support."""
    raise ValueError("Non-finite JSON constant")


def bounded_integer(raw):
    """Disallow giant numeric fields before integer allocation."""
    if len(raw) > 12:
        raise ValueError("Oversized JSON integer")
    return int(raw)


def bounded_float(raw):
    """Disallow gigantic or nonfinite floating point JSON values."""
    if len(raw) > 32:
        raise ValueError("Oversized JSON float")
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("Non-finite JSON float")
    return value


def decode_bounded(data):
    """Decode one entire valid UTF-8 document within a fixed size cap."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("JSON byte envelope size invalid")
    try:
        text = data.decode("utf-8", errors="strict")
        result = json.loads(
            text, object_pairs_hook=unique_pairs,
            parse_constant=reject_constant,
            parse_int=bounded_integer, parse_float=bounded_float)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ValueError("Invalid JSON envelope") from error
    if type(result) is not dict:
        raise ValueError("JSON root must be an object")
    return result


def check_utc(value):
    """Require a real UTC second-resolution timestamp."""
    if type(value) is not str or not UTC_STAMP.fullmatch(value):
        raise ValueError("Unverified timestamp shape")
    datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def check_row(row):
    """Check documented field shapes, not unverified region identities."""
    if type(row) is not dict:
        raise ValueError("Alert row must be an object")
    if (type(row.get("slug")) is not str
            or not 0 < len(row["slug"]) <= 96):
        raise ValueError("Invalid region slug")
    if row.get("type") not in ("state", "district"):
        raise ValueError("Unsupported region type")
    if row.get("level") not in ("red", "yellow"):
        raise ValueError("Unsupported alert level")
    if row.get("type") == "district":
        parent = row.get("oblast_slug")
        if type(parent) is not str or not 0 < len(parent) <= 96:
            raise ValueError("District oblast slug missing")
    check_utc(row.get("started_at"))


def envelope_shape(document):
    """Describe parsed shape without certifying all-clear or completeness."""
    check_utc(document.get("updated_at"))
    active, rows = document.get("active"), document.get("alerts")
    if type(active) is not int or not 0 <= active <= 10000:
        raise ValueError("Invalid active metadata")
    if type(rows) is not list or len(rows) > MAX_ROWS:
        raise ValueError("Invalid bounded alerts list")
    for item in rows:
        check_row(item)
    return {
        "parsed_entries": len(rows),
        "claimed_active": active,
        "complete_national_snapshot_verified": False,
        "may_confirm_all_clear": False,
    }


def fixture(active, rows):
    """Build a synthetic example matching the documented envelope shape."""
    return {
        "updated_at": "2026-08-31T08:47:35Z",
        "active": active,
        "alerts": rows,
    }


def example_row():
    """Use only a synthetic Kyiv-oblast district, not live status."""
    return {
        "slug": "brovarskii-raion",
        "type": "district", "level": "yellow",
        "oblast_slug": "kyivska",
        "started_at": "2026-08-31T08:21:06Z",
    }


def assert_bad(raw):
    """Fail closed on one malformed or ambiguous synthetic byte payload."""
    try:
        envelope_shape(decode_bounded(raw))
    except ValueError:
        return
    raise AssertionError("Unsafe JSON envelope accepted")


def run_cases():
    """Check documented abbreviated examples and malformed inputs."""
    row = example_row()
    positive = (fixture(43, [row]), fixture(1, [row]), fixture(0, []))
    for record in positive:
        parsed = envelope_shape(decode_bounded(json.dumps(record).encode()))
        assert not parsed["complete_national_snapshot_verified"]
        assert not parsed["may_confirm_all_clear"]
    bad = [
        b"", b"[]", b"null", b"not-json", b"{", b"{}",
        b'{"updated_at":"a","updated_at":"b","active":0,"alerts":[]}',
        b'{"alerts":[{"slug":"a","slug":"b"}]}',
        b'{"active":NaN}', b'{"active":Infinity}',
        b"\xff", b"\xef\xbb\xbf{}",
        json.dumps(fixture(True, [row])).encode(),
        json.dumps(fixture(-1, [])).encode(),
        json.dumps(fixture(0, [row] * 301)).encode(),
        json.dumps(fixture(1, [row | {"level": "unknown"}])).encode(),
        json.dumps(fixture(1, [row | {"started_at": None}])).encode(),
        json.dumps(fixture(1, [row | {"slug": ""}])).encode(),
        json.dumps(fixture(1, [row | {"type": "community"}])).encode(),
        json.dumps(fixture(1, [row | {"oblast_slug": None}])).encode(),
        json.dumps(fixture(1, [row | {"started_at": "2026-02-31T00:00:00Z"}])).encode(),
        b" " * (MAX_BYTES + 1),
        b'{"active":999999999999999999999999}',
    ]
    for data in bad:
        assert_bad(data)
    return len(positive), len(bad)


def main():
    """Exercise only synthetic bytes, without network or device access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    positive, negative = run_cases()
    logger.info(
        "TRYVOHA_JSON_ENVELOPE=PASS positive={} negative={} "
        "max_bytes={} provider_runtime=NO_GO offline",
        positive, negative, MAX_BYTES)


if __name__ == "__main__":
    main()
