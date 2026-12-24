#!/usr/bin/env python3
"""Assess .474 first-boot evidence without conflating logs and retained state."""

import argparse
import json
import math
from pathlib import Path

from loguru import logger

VERSION = "0.115.474-dev"
RGB = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts")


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


def evaluate(data):
    """Separate delivery, window coverage and successful measurements."""
    if not isinstance(data, dict) or data.get("version") != VERSION:
        return {"status": "WRONG_VERSION", "measurement_pass": False}
    if data.get("services_invoked") != 0 or data.get("read_only") is not True:
        return {"status": "NOT_READONLY", "measurement_pass": False}
    boot = boot_gate(data.get("samples"))
    terminal = data.get("terminal")
    if not isinstance(terminal, dict):
        terminal = {}
    outcome = terminal.get("status", "NO_RECORDS")
    reasons = terminal.get("reasons")
    reason_names = {"paused", "unsupported", "missing_frame",
                    "incomplete_frame", "failed_display", "invalid_owner",
                    "active_render", "submit_failed"}
    reason_valid = (isinstance(reasons, dict)
                    and set(reasons) == reason_names
                    and all(type(v) is int and 0 <= v <= 180
                            for v in reasons.values())
                    and sum(reasons.values()) == terminal.get("busy"))
    complete = (reason_valid and outcome == "COMPLETE" and terminal.get("attempts") == 8
                and terminal.get("ok") == 8 and terminal.get("fail") == 0)
    return {"status": boot, "terminal_status": outcome,
            "measurement_pass": boot == "PASS_SAMPLED_BOOT_ONLY" and complete,
            "optical_acceptance": False, "timing_proof": False,
            "release_go": False}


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
    logger.info("MEMORY474_BOOT_GATE={} measured={}", result["status"],
                result["measurement_pass"])
    return 0 if result["measurement_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
