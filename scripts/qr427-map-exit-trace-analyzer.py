#!/usr/bin/env python3
"""Analyze saved QR427 Map-exit LVGL timing without touching the ESP32."""

import argparse
from collections.abc import Iterable
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from statistics import median

from loguru import logger

MAX_BYTES = 20 * 1024 * 1024
MAX_EVENTS = 256
MAX_ELAPSED_MS = 60_000
UINT32_MODULUS = 1 << 32
ROUTES = {0: "Map_to_Home", 2: "Map_to_Weather", 6: "Map_to_Fullscreen"}
REQUEST = re.compile(r"QR427_MAP_EXIT_REQ ms=(\d+) from=1 to=(\d+)")
LOADED = re.compile(r"QR427_MAP_EXIT_ON_LOAD ms=(\d+) from=1 to=(\d+)")
PROFILE = re.compile(
    r"TRANSITION_PROFILE page=(\d+) animated=(\d+) requested_ms=\d+ "
    r"frames=(\d+) first_ms=(\d+) end_ms=(\d+) loaded_ms=(\d+) "
    r"render_max_ms=(\d+) gap_max_ms=(\d+) loaded=(\d+) complete=(\d+)"
)


def elapsed(start: int, end: int) -> int | None:
    """Return unsigned millis elapsed, rejecting implausibly long intervals."""
    if not all(type(value) is int and 0 <= value < UINT32_MODULUS
               for value in (start, end)):
        return None
    result = (end - start) % UINT32_MODULUS
    return result if result <= MAX_ELAPSED_MS else None


def classify(line: str) -> tuple[str | None, tuple[int, ...]]:
    """Recognize only bounded, version-specific diagnostic markers."""
    for category, pattern in (
        ("request", REQUEST), ("loaded", LOADED), ("profile", PROFILE)
    ):
        match = pattern.search(line)
        if match:
            return category, tuple(map(int, match.groups()))
    return None, ()


def receive_request(events: list[dict], fields: tuple[int, ...]) -> bool:
    """Record one route request, allowing at most 256 numeric events."""
    started, destination = fields
    if destination not in ROUTES or not 0 <= started < UINT32_MODULUS:
        return False
    if len(events) >= MAX_EVENTS:
        raise ValueError("Map-exit event limit exceeded")
    events.append({
        "to": destination, "requested_ms": started,
        "on_load_delta_ms": None, "profile": None,
    })
    return True


def choose_event(events: list[dict], destination: int,
                 property_name: str) -> dict | None:
    """Match exactly one outstanding request or declare ambiguity."""
    pending = [event for event in events
               if event["to"] == destination and event[property_name] is None]
    return pending[0] if len(pending) == 1 else None


def receive_loaded(events: list[dict], fields: tuple[int, ...]) -> bool:
    """Attach on_load only when exactly one destination matches."""
    stamp, destination = fields
    if destination not in ROUTES:
        return False
    match = choose_event(events, destination, "on_load_delta_ms")
    if match is None:
        return False
    delta = elapsed(match["requested_ms"], stamp)
    if delta is None:
        return False
    match["on_load_delta_ms"] = delta
    return True


def receive_profile(events: list[dict], fields: tuple[int, ...]) -> bool:
    """Attach bounded LVGL report, never claim a physical LCD scanout."""
    page, animated, frames, first, end, loaded_ms, render, gap, loaded, complete = fields
    if (page not in ROUTES or animated != 0 or loaded not in (0, 1)
            or complete not in (0, 1) or not 0 <= frames < UINT32_MODULUS
            or any(not 0 <= v < UINT32_MODULUS
                   for v in (first, end, loaded_ms, render, gap))):
        return False
    match = choose_event(events, page, "profile")
    if match is None:
        return False
    match["profile"] = {
        "frames": frames, "first_ms": first, "end_ms": end,
        "loaded_ms": loaded_ms, "render_max_ms": render,
        "gap_max_ms": gap, "loaded": loaded, "complete": complete,
    }
    return True


def scan(lines: Iterable[str]) -> tuple[list[dict], dict[str, int]]:
    """Read log markers sequentially, counting unmatched/ambiguous evidence."""
    events = []
    invalid = {"request": 0, "loaded": 0, "profile": 0}
    for line in lines:
        kind, fields = classify(line)
        if kind is None:
            continue
        action = {"request": receive_request, "loaded": receive_loaded,
                  "profile": receive_profile}[kind]
        if not action(events, fields):
            invalid[kind] += 1
    return events, invalid


def percentile(values: list[int], fraction: float) -> int | None:
    """Return the historical rounded-index sample quantile, not nearest rank."""
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, int((len(ordered) - 1) * fraction + 0.5))
    return ordered[index]


def summarize_route(events: list[dict], destination: int) -> dict:
    """Summarize one route without exposing identifiers or raw log lines."""
    related = [event for event in events if event["to"] == destination]
    profiles = [event["profile"] for event in related
                if event["profile"] is not None]
    first = [sample["first_ms"] for sample in profiles if sample["frames"]]
    render = [sample["render_max_ms"] for sample in profiles]
    loaded = [event["on_load_delta_ms"] for event in related
              if event["on_load_delta_ms"] is not None]
    return {
        "requests": len(related),
        "on_load_matched": len(loaded),
        "render_profiles": len(profiles),
        "complete_profiles": sum(sample["complete"] == 1 for sample in profiles),
        "missing_profiles": len(related) - len(profiles),
        "on_load_ms_max": max(loaded) if loaded else None,
        "on_load_ms_median": median(loaded) if loaded else None,
        "first_lvgl_render_ms_p95": percentile(first, 0.95),
        "render_max_ms": max(render) if render else None,
    }


def summarize(events: list[dict], invalid: dict[str, int]) -> dict:
    """Issue a bounded diagnostic result with an explicit NO optical claim."""
    routes = {name: summarize_route(events, page)
              for page, name in ROUTES.items()}
    unmatched = sum(invalid.values())
    incomplete = sum(route["missing_profiles"] for route in routes.values())
    return {
        "status": ("ROUTE_TIMING_SAMPLES_OPTICAL_UNVERIFIED" if events
                   else "NO_QR427_MAP_EXIT_MARKERS_OPTICAL_UNVERIFIED"),
        "map_exit_requests": len(events),
        "routes": routes,
        "unmatched_or_ambiguous_markers": invalid,
        "unmatched_total": unmatched,
        "incomplete_requests": incomplete,
        "is_physical_lcd_scanout_proof": False,
        "visual_flicker_proven_resolved": False,
        "causal_conclusion": "NOT_DETERMINABLE_FROM_LVGL_LOG_ALONE",
        "device_calls": 0, "ota_attempts": 0, "uart_opens": 0,
    }


def read_snapshot(path: Path) -> bytes:
    """Read bounded regular-file bytes and reject detected mutation."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Log must be a readable local regular file") from exc
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_BYTES:
            raise ValueError("Unsafe or oversized log")
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > MAX_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Log changed during inspection")
    return raw


def analyze(path: Path) -> dict:
    """Bind numeric route summaries to the same bounded input bytes."""
    raw = read_snapshot(path)
    text = raw.decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    events, invalid = scan(text.split("\n"))
    result = summarize(events, invalid)
    result["input_sha256"] = sha256(raw).hexdigest()
    return result


def save(path: Path, result: dict) -> None:
    """Create a private summary exclusively; never overwrite existing files."""
    raw = (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode()
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as output:
        output.write(raw)
        output.flush()
        os.fsync(output.fileno())


def main() -> None:
    """Expose command-line help and an optional private JSON summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True,
                        help="Existing local private QR427 Native API log")
    parser.add_argument("--output", type=Path,
                        help="New aggregate report path; never overwritten")
    arguments = parser.parse_args()
    result = analyze(arguments.input)
    if arguments.output:
        save(arguments.output, result)
    logger.info("QR427_MAP_EXIT_TRACE={} events={} incomplete={} "
                "optical=UNVERIFIED no_device=true", result["status"],
                result["map_exit_requests"], result["incomplete_requests"])


if __name__ == "__main__":
    main()
