#!/usr/bin/env python3
"""Audit bounded VSYNC timing traces; never claim optical frame proof."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import statistics
from typing import Any

from loguru import logger

MAX_BYTES = 2**21
MAX_EVENTS = 20000
DURATION = 610000000
MAX_GAP = 1000000
MASK = 0xffffffff


def unique(pairs: list[tuple[str, Any]]) -> dict:
    """Reject duplicate fields, including in nested metadata."""
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate JSON field")
        result[name] = value
    return result


def reject_constant(value: str) -> None:
    """Reject nonstandard numeric values."""
    raise ValueError("Invalid JSON numeric field")


def source_bytes(path: Path) -> bytes:
    """Read one bounded regular-file snapshot without following symlinks."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Unreadable trace source") from exc
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
            raise ValueError("Unsafe trace source")
        chunks, size = [], 0
        while size <= MAX_BYTES:
            chunk = os.read(fd, min(65536, MAX_BYTES + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        raw = b"".join(chunks)
        after = os.fstat(fd)
        if (len(raw) != before.st_size or len(raw) > MAX_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Trace changed during read")
    finally:
        os.close(fd)
    return raw


def uint(value: Any, maximum: int = MASK) -> int:
    """Require strict integer values, never boolean or float aliases."""
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("Invalid unsigned field")
    return value


def parse(raw: bytes) -> list[dict]:
    """Check exact schema, footer, provenance and raw event digest."""
    if not raw or len(raw) > MAX_BYTES or not raw.endswith(b"\n"):
        raise ValueError("Missing or incomplete trace bytes")
    lines = raw.splitlines(keepends=True)
    if not 4 <= len(lines) <= MAX_EVENTS + 2:
        raise ValueError("Invalid trace record count")
    try:
        rows = [json.loads(line.decode("utf-8"), object_pairs_hook=unique,
                           parse_constant=reject_constant,
                           parse_float=reject_constant) for line in lines]
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Malformed trace JSON") from exc
    meta, footer = rows[0], rows[-1]
    expected = {"kind": "meta", "schema": "usp-vsync477-v1",
                "source": "synthetic_host", "version": "0.115.477-dev"}
    if meta != expected:
        raise ValueError("Only the isolated host trace schema is supported")
    if (type(footer) is not dict or set(footer) != {
            "kind", "outcome", "count", "dropped", "events_sha256"}
            or footer["kind"] != "summary" or footer["outcome"] != "COMPLETE"
            or uint(footer["count"], MAX_EVENTS) != len(rows) - 2
            or uint(footer["dropped"]) != 0
            or footer["events_sha256"] != sha256(b"".join(lines[1:-1])).hexdigest()):
        raise ValueError("Incomplete/lost/unbound trace")
    return rows[1:-1]


def intervals(events: list[dict]) -> list[int]:
    """Recompute all modulo-u32 gaps and enforce the final marker."""
    previous, gaps = None, []
    for index, row in enumerate(events, 1):
        if type(row) is not dict or set(row) != {"seq", "tick_us", "event"}:
            raise ValueError("Invalid event schema")
        if uint(row["seq"], MAX_EVENTS) != index:
            raise ValueError("Sequence discontinuity")
        if row["event"] != ("end" if index == len(events) else "vsync"):
            raise ValueError("Unexpected terminal/event kind")
        tick = uint(row["tick_us"])
        if previous is not None:
            gap = (tick - previous) & MASK
            if not 0 < gap <= MAX_GAP:
                raise ValueError("Timestamp discontinuity")
            gaps.append(gap)
        previous = tick
    total = sum(gaps)
    if not DURATION <= total <= DURATION + MAX_GAP or total - gaps[-1] >= DURATION:
        raise ValueError("Invalid capture duration/terminal position")
    return gaps


def audit(raw: bytes) -> dict:
    """Provide controller timing statistics, not visible refresh claims."""
    events = parse(raw)
    gaps = intervals(events)
    ordered = sorted(gaps)
    return {"status": "HOST_TRACE_COMPLETE_NOT_PHYSICAL",
            "events": len(events), "elapsed_us": sum(gaps),
            "min_gap_us": min(gaps), "max_gap_us": max(gaps),
            "mean_gap_us": statistics.mean(gaps),
            "p95_gap_us": ordered[(95 * len(ordered) + 99) // 100 - 1],
            "input_sha256": sha256(raw).hexdigest(),
            "actual_device_trace": False, "optical_proof": False,
            "release_go": False}


def main() -> int:
    """Write exclusive offline analysis of a synthetic trace."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = audit(source_bytes(args.input))
        raw = (json.dumps(report, indent=2, allow_nan=False) + "\n").encode()
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
    except (OSError, ValueError, RecursionError):
        logger.error("VSYNC477_TRACE=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("VSYNC477_TRACE={} events={}", report["status"], report["events"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
