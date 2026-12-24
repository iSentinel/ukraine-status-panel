#!/usr/bin/env python3
"""Summarize QR426 inherited Map timing markers from an existing private log.

This tool never connects to, reboots or flashes the physical ESP32.
"""

import argparse
from collections.abc import Iterable
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat

from loguru import logger

MAP_ENTRY = re.compile(r"QR425_MAP_ENTRY ms=(\d+) cached=(\d+) target=(\d+)")
PALETTE_BEGIN = re.compile(r"QR425_PALETTE_BEGIN ms=(\d+)")
PALETTE_END = re.compile(r"QR425_PALETTE_END ms=(\d+) palette=(\d+)")
RENDER_DONE = re.compile(r"Rendered frame revision=\S+ changes=(\d+) duration=(\d+) ms")
MAX_INPUT_BYTES = 20 * 1024 * 1024
MODULUS = 1 << 32


def gap_ms(start: int, end: int) -> int:
    """Compute unsigned elapsed milliseconds, including millis() rollover."""
    if any(type(v) is not int or not 0 <= v < MODULUS for v in (start, end)):
        raise ValueError("Invalid device timestamp")
    return (end - start) % MODULUS


def percentile(values: list[int], fraction: float) -> int | None:
    """Produce an observed discrete percentile without rounding raw samples."""
    if not values:
        return None
    index = min(len(values) - 1, int((len(values) - 1) * fraction + 0.5))
    return sorted(values)[index]


def parse_marker(line: str) -> tuple[str | None, tuple[int, ...]]:
    """Recognize only hardcoded Map/render timing markers."""
    for kind, expression in (
        ("entry", MAP_ENTRY), ("palette_begin", PALETTE_BEGIN),
        ("palette_end", PALETTE_END), ("render_done", RENDER_DONE)
    ):
        result = expression.search(line)
        if result:
            tokens = result.groups()
            if any(len(value) > 10 for value in tokens):
                raise ValueError("Timing marker exceeds uint32 range")
            fields = tuple(int(value) for value in tokens)
            if any(value >= MODULUS for value in fields):
                raise ValueError("Timing marker exceeds uint32 range")
            return kind, fields
    return None, ()


def scan_lines(lines: Iterable[str]) -> tuple[list[dict], list[int],
                                               list[int], list[int], int]:
    """Measure known timing markers without preserving raw log content."""
    entries = []
    palette_ms = []
    render_ms = []
    render_changes = []
    open_begin = None
    unmatched_end = 0
    for line in lines:
        kind, fields = parse_marker(line)
        if kind == "entry":
            entries.append({"ms": fields[0],
                            "palette_cached": fields[1],
                            "palette_target": fields[2]})
        elif kind == "palette_begin":
            if open_begin is not None:
                unmatched_end += 1
            open_begin = fields[0]
        elif kind == "palette_end":
            if open_begin is None:
                unmatched_end += 1
            else:
                elapsed = gap_ms(open_begin, fields[0])
                if elapsed <= 60000:
                    palette_ms.append(elapsed)
                else:
                    unmatched_end += 1
                open_begin = None
        elif kind == "render_done":
            render_changes.append(fields[0])
            render_ms.append(fields[1])
    return entries, palette_ms, render_ms, render_changes, (
        int(open_begin is not None) + unmatched_end)


def summarize(lines: Iterable[str]) -> dict:
    """Report timing distributions but never claim LCD optical smoothness."""
    entries, palette, render, changes, incomplete = scan_lines(lines)
    return {
        "status": ("TIMING_MARKERS_PRESENT_OPTICAL_UNVERIFIED"
                   if entries else "NO_MAP_ENTRY_MARKERS_OPTICAL_UNVERIFIED"),
        "map_entries": len(entries),
        "entry_palette_mismatch": sum(
            item["palette_cached"] != item["palette_target"] for item in entries),
        "palette_transactions_completed": len(palette),
        "palette_transactions_incomplete": incomplete,
        "palette_duration_ms_max": max(palette) if palette else None,
        "palette_duration_ms_p95": percentile(palette, 0.95),
        "palette_over_16ms_count": sum(v > 16 for v in palette),
        "render_frames": len(render),
        "render_duration_ms_max": max(render) if render else None,
        "render_duration_ms_p95": percentile(render, 0.95),
        "render_over_40ms_count": sum(v > 40 for v in render),
        "render_changes_max": max(changes) if changes else None,
        "map_first_device_ms": entries[0]["ms"] if entries else None,
        "map_last_device_ms": entries[-1]["ms"] if entries else None,
        "timing_is_not_optical_acceptance": True,
        "causal_jitter_conclusion": "NOT_DETERMINABLE_FROM_LOG_ALONE",
        "device_network_calls": 0,
        "usb_uart_opens": 0,
        "ota_attempts": 0,
    }


def read_snapshot(path: Path) -> bytes:
    """Read bounded regular log bytes and reject detected concurrent writes."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Unreadable private log") from exc
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_INPUT_BYTES:
            raise ValueError("Unsafe or oversized private log")
        raw = stream.read(MAX_INPUT_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > MAX_INPUT_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Log changed during inspection")
    return raw


def run(source: Path) -> dict:
    """Read a bounded local log, not any network or serial transport."""
    raw = read_snapshot(source)
    text = raw.decode("utf-8", errors="replace")
    return summarize(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))


def save_report(path: Path, report: dict) -> None:
    """Save aggregate-only JSON without replacing prior evidence."""
    payload = (json.dumps(report, indent=2, allow_nan=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def main() -> int:
    """Print aggregate stats and optionally save exclusive private JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True,
                        help="Saved private ESPHome Native API log")
    parser.add_argument("--output", type=Path,
                        help="New JSON report; file must not exist")
    args = parser.parse_args()
    try:
        result = run(args.input)
        result["analyzed_at_utc"] = datetime.now(timezone.utc).isoformat()
        if args.output:
            save_report(args.output, result)
    except (OSError, ValueError, OverflowError):
        logger.error("QR426_MAP_TIMING_ANALYSIS=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("QR426_MAP_TIMING_ANALYSIS={} entries={} palette={} "
                "render={} optical=UNVERIFIED no_device_contact=true",
                result["status"], result["map_entries"],
                result["palette_transactions_completed"],
                result["render_frames"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
