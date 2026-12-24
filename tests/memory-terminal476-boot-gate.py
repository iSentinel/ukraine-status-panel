#!/usr/bin/env python3
"""Assess .476 first-boot evidence without conflating logs and retained state."""

import argparse
import json
import math
import re
from pathlib import Path

from loguru import logger

VERSION = "0.115.476-dev"
RGB = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts")
LOG_FIELDS = (
    'admission',
    'status',
    'captured',
    'start_us',
    'end_us',
    'internal_done',
    'dma_done',
    'psram_free_done',
    'page_epoch',
    'page_after',
    'late_before',
    'late_after',
    'restart_before',
    'restart_after',
    'internal_free',
    'internal_largest',
    'dma_free',
    'dma_largest',
    'psram_free',
)
LOG = re.compile(r"MEMORY_WINDOW476 " +
                 " ".join(fr"{key}=([0-9]{{1,20}})" for key in LOG_FIELDS))
REASON_NAMES = {"paused", "unsupported", "missing_frame", "incomplete_frame",
                "failed_display", "invalid_owner", "active_render", "submit_failed"}


def number(value):
    """Reject missing, nonfinite and Boolean sensor values."""
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def boot_gate(samples):
    """Require coverage across the experiment and reject observed resets."""
    if not isinstance(samples, list) or len(samples) < 2:
        return "INSUFFICIENT_SAMPLES"
    previous = None
    for sample in samples:
        if not isinstance(sample, dict):
            return "INVALID_SAMPLE"
        elapsed, uptime = sample.get("elapsed_s"), sample.get("uptime_s")
        rgb = sample.get("rgb")
        if not number(elapsed) or not number(uptime):
            return "INVALID_SAMPLE"
        if not isinstance(rgb, dict) or any(not number(rgb.get(k)) for k in RGB):
            return "MISSING_RGB"
        if any(rgb[k] != 0 for k in RGB):
            return "RGB_NONZERO"
        if previous:
            if uptime < previous[1]:
                return "UPTIME_DECREASE"
            if not 0 < elapsed - previous[0] <= 20:
                return "SAMPLE_GAP"
            if uptime - previous[1] > elapsed - previous[0] + 20:
                return "UPTIME_DISCONTINUITY"
        previous = elapsed, uptime
    if samples[0]["uptime_s"] >= 60 or samples[-1]["uptime_s"] < 240:
        return "WINDOW_NOT_COVERED"
    if samples[-1]["uptime_s"] - samples[0]["uptime_s"] < 180:
        return "WINDOW_NOT_COVERED"
    if abs((samples[-1]["elapsed_s"] - samples[0]["elapsed_s"]) -
           (samples[-1]["uptime_s"] - samples[0]["uptime_s"])) > 20:
        return "UPTIME_DISCONTINUITY"
    return "PASS_SAMPLED_BOOT_ONLY"


def terminal_complete(terminal):
    """Require full retained counters, not only a status label."""
    if not isinstance(terminal, dict) or terminal.get("status") != "COMPLETE":
        return False
    keys = ("end", "polls", "busy", "cooldown", "attempts", "ok", "fail")
    if any(type(terminal.get(k)) is not int for k in keys):
        return False
    end, polls, busy, cooldown, attempts, ok, fail = (terminal[k] for k in keys)
    reasons = terminal.get("reasons")
    return (end == 2 and attempts == ok == 8 and fail == 0
            and 0 <= polls <= 4865 and 0 <= busy <= 4865
            and 0 <= cooldown <= 4865 and polls == busy + cooldown + attempts
            and isinstance(reasons, dict) and set(reasons) == REASON_NAMES
            and all(type(v) is int and 0 <= v <= 4865 for v in reasons.values())
            and sum(reasons.values()) == busy)


def valid_record(record, previous_end):
    """Validate the reduced-scope log and elapsed-time contract."""
    if not isinstance(record, dict) or not number(record.get("elapsed_s")):
        return None
    raw = record.get("record")
    match = LOG.fullmatch(raw) if isinstance(raw, str) else None
    if not match:
        return None
    r = dict(zip(LOG_FIELDS, map(int, match.groups())))
    if (r["admission"], r["status"], r["captured"]) != (1, 0, 1):
        return None
    times = [r[k] for k in ("start_us", "internal_done", "dma_done",
                            "psram_free_done", "end_us")]
    if (times != sorted(times) or times[0] <= previous_end
            or not 60_000_000 <= times[0] < 240_000_000
            or times[-1] - times[0] > 2000):
        return None
    if any(r[k] > 0xFFFFFFFF for k in LOG_FIELDS if k not in (
            "start_us", "end_us", "internal_done", "dma_done", "psram_free_done")):
        return None
    if (r["page_epoch"] != r["page_after"]
            or any(r[k] != 0 for k in ("late_before", "late_after",
                                       "restart_before", "restart_after"))):
        return None
    if (r["internal_largest"] > r["internal_free"]
            or r["dma_largest"] > r["dma_free"]):
        return None
    return times[-1]


def log_status(data):
    """Distinguish missing or invalid log evidence from retained success."""
    logs = data.get("memory_logs")
    if data.get("log_overflow") is not False or data.get("log_rejected") != 0:
        return "REJECTED_OR_OVERFLOW"
    if not isinstance(logs, list) or len(logs) != 8:
        return "INCOMPLETE_LOGS"
    previous_end = -1
    for record in logs:
        previous_end = valid_record(record, previous_end)
        if previous_end is None:
            return "INVALID_LOG"
    return "PASS_REDUCED_SCOPE"


def evaluate(data):
    """Keep boot health, retained success and reduced-scope evidence distinct."""
    if not isinstance(data, dict) or data.get("version") != VERSION:
        return {"status": "WRONG_VERSION", "measurement_pass": False}
    if data.get("services_invoked") != 0 or data.get("read_only") is not True:
        return {"status": "NOT_READONLY", "measurement_pass": False}
    boot = boot_gate(data.get("samples"))
    terminal = data.get("terminal")
    outcome = terminal.get("status", "NO_RECORDS") if isinstance(terminal, dict) else "NO_RECORDS"
    retained = terminal_complete(terminal)
    logs = log_status(data)
    passed = (boot == "PASS_SAMPLED_BOOT_ONLY" and retained
              and data.get("session_status") == "COMPLETED"
              and logs == "PASS_REDUCED_SCOPE")
    return {"status": boot, "terminal_status": outcome,
            "retained_complete": retained, "log_status": logs,
            "measurement_pass": passed, "scope": "internal_dma_pairs_psram_free_only",
            "psram_largest_measured": False, "optical_acceptance": False,
            "timing_proof": False, "release_go": False}


def main():
    """Read an offline evidence JSON and emit a separate exclusive verdict."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(json.loads(args.input.read_text()))
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    logger.info("MEMORY476_BOOT_GATE={} measured={}", result["status"],
                result["measurement_pass"])
    return 0 if result["measurement_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
