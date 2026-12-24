#!/usr/bin/env python3
"""Audit selected LVGL render and RGB wait logs, without hardware contact."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from statistics import median

from loguru import logger

MAX_BYTES = 20 * 1024 * 1024
REFRESH = re.compile(
    r"LVGL_REFRESH_PROFILE seq=(\d+) handler_ms=(\d+) pre_ms=(\d+) "
    r"render_ms=(\d+) post_ms=(\d+) render_seen=(YES|NO) "
    r"refresh_paused=(YES|NO) dispatch_ms=(\d+) layout_ms=(\d+) "
    r"prepare_ms=(\d+) ready_seen=(YES|NO)"
)
WAIT = re.compile(
    r"LVGL_FLUSH_WAIT_PROFILE seq=(\d+) wait_ms=(\d+) complete=(YES|NO)"
)
FIELDS = ("handler_ms", "pre_ms", "render_ms", "post_ms",
          "dispatch_ms", "layout_ms", "prepare_ms")


def parse_refresh(line: str) -> dict | None:
    """Accept only exact known LVGL refresh timing marker format."""
    match = REFRESH.search(line)
    if not match:
        return None
    fields = match.groups()
    values = dict(zip(FIELDS, map(int, fields[1:5] + fields[7:10])))
    values["seq"] = int(fields[0])
    values["render_seen"] = fields[5] == "YES"
    values["refresh_paused"] = fields[6] == "YES"
    values["ready_seen"] = fields[10] == "YES"
    return values


def sample_stats(values: list[int | float]) -> dict:
    """Report selected-log numeric statistics, never population percentiles."""
    if not values:
        return {"count": 0, "median": None, "max": None, "p95": None}
    ordered = sorted(values)
    rank = min(len(ordered) - 1, int((len(ordered) - 1) * 0.95 + 0.5))
    return {
        "count": len(values), "median": median(values),
        "max": max(values), "p95": ordered[rank],
    }


def aggregate(records: list[dict], waits: list[tuple[int, int, str]],
              extra: dict[str, int]) -> dict:
    """Quantify logged phases without treating samples as all LVGL frames."""
    timing = {
        field: sample_stats([record[field] for record in records])
        for field in FIELDS
    }
    share = [round(item["render_ms"] * 100 / item["handler_ms"], 1)
             for item in records if item["handler_ms"] > 0]
    return {
        "status": ("SAMPLED_LVGL_PHASES_OPTICAL_UNVERIFIED" if records
                   else "NO_REFRESH_PHASE_MARKERS_OPTICAL_UNVERIFIED"),
        "sampled_refresh_records": len(records),
        "sampled_wait_records": len(waits),
        "phases": timing,
        "render_share_percent_selected_records": sample_stats(share),
        "wait_ms_selected_records": sample_stats([w[1] for w in waits]),
        "wait_complete_yes": sum(w[2] == "YES" for w in waits),
        "refresh_ready_yes": sum(r["ready_seen"] for r in records),
        "refresh_paused_yes": sum(r["refresh_paused"] for r in records),
        "rgb_late_completion_markers": extra["late"],
        "rgb_hard_restart_markers": extra["hard"],
        "rgb_native_dma_slow_markers": extra["dma"],
        "sampling_warning": (
            "The firmware logs early refreshes and rate-limited slow "
            "handlers (>=50ms). These medians are not all-frame medians."
        ),
        "flush_wait_warning": (
            "Wait logs are also rate-limited. Sparse records cannot "
            "exclude unseen slow waits or frame-sync defects."
        ),
        "causal_attribution": "NOT_PROVEN",
        "physical_optical_acceptance": False,
        "device_calls": 0, "uart_opens": 0, "ota_attempts": 0,
    }


def read_snapshot(path: Path) -> bytes:
    """Read one bounded regular-file snapshot and reject detected mutation."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Only readable local regular logs are supported") from exc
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
    """Derive selected statistics and digest from the same bounded bytes."""
    raw = read_snapshot(path)
    records, waits = [], []
    extra = {"late": 0, "hard": 0, "dma": 0}
    # Preserve the original universal-newline file iteration semantics.
    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    for line in text.split("\n"):
        refresh = parse_refresh(line)
        if refresh:
            records.append(refresh)
        match = WAIT.search(line)
        if match:
            waits.append((int(match[1]), int(match[2]), match[3]))
        extra["late"] += "Native RGB frame completion was late" in line
        extra["hard"] += "Native RGB frame timeout confirmed" in line
        extra["dma"] += "Native framebuffer DMA exceeded" in line
    output = aggregate(records, waits, extra)
    output["input_sha256"] = sha256(raw).hexdigest()
    return output


def main() -> None:
    """Print bounded diagnostics and optionally write an exclusive report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = analyze(args.input)
    if args.output:
        raw = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as output:
            output.write(raw); output.flush(); os.fsync(output.fileno())
    logger.info("QR427_SHARED_RENDER_AUDIT={} records={} wait={} "
                "late={} hard={} optical=UNVERIFIED", result["status"],
                result["sampled_refresh_records"], result["sampled_wait_records"],
                result["rgb_late_completion_markers"],
                result["rgb_hard_restart_markers"])


if __name__ == "__main__":
    main()
