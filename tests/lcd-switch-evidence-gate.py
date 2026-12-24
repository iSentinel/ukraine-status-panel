#!/usr/bin/env python3
"""Fail closed on UART screen-switch evidence contaminated by startup."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from loguru import logger


MAX_LOG_BYTES = 1000000
ANSI = re.compile(r"\x1b\[[0-9;]*m")
MARKERS = {
    "startup": ("Running through setup()", "LVGL_SETUP_PROFILE phase=start"),
    "switch": ("TRANSITION_PROFILE",),
    "late_complete": ("Native RGB frame completion was late",),
    "hard_restart": ("Native RGB frame timeout confirmed",),
    "flush_submit": ("LVGL_FLUSH_SUBMIT_PROFILE",),
    "flush_wait": ("LVGL_FLUSH_WAIT_PROFILE",),
    "panic": ("Guru Meditation", "Task watchdog", "Brownout detector"),
}


def arguments():
    """Accept only an existing bounded log and an unused output path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.log.is_symlink() or not args.log.is_file()
            or not 0 < args.log.stat().st_size <= MAX_LOG_BYTES):
        parser.error("Input must be a nonempty bounded regular log")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new with an existing parent")
    return args


def analyze(raw):
    """Never infer physical display integrity from sampled UART text."""
    clean = ANSI.sub("", raw.decode("utf-8", errors="replace"))
    counts = {name: sum(clean.count(token) for token in tokens)
              for name, tokens in MARKERS.items()}
    boot = counts["startup"] > 0
    if boot:
        status = "BOOT_CONTAMINATED_NO_SWITCH_ACCEPTANCE"
    elif counts["switch"] == 0:
        status = "NO_SCREEN_SWITCH_EVIDENCE"
    else:
        status = "TRANSITION_LOG_ONLY_HW_CONFIRMATION_MISSING"
    blockers = ["hardware_frame_trace_missing",
                "human_visual_timestamp_missing"]
    if boot:
        blockers.append("startup_contaminates_runtime_timing")
    if counts["switch"] == 0:
        blockers.append("screen_switch_marker_missing")
    return {
        "status": status,
        "counts": counts,
        "blockers": blockers,
        "has_human_marker": False,
        "physical_frame_trace_authenticated": False,
        "screen_switch_flicker_absent_proven": False,
        "manual_visual_acceptance": False,
        "no_device_contact": True,
        "software_analysis_only": True,
    }


def main():
    """Store a private diagnostic result without opening the serial port."""
    args = arguments()
    raw = args.log.read_bytes()
    report = analyze(raw)
    report.update({
        "analyzed_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_log_sha256": sha256(raw).hexdigest(),
        "source_bytes": len(raw),
    })
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    args.output.chmod(0o600)
    logger.info("LCD_SWITCH_UART_GATE={} blockers={} "
                "hardware_contact=False", report["status"],
                len(report["blockers"]))


if __name__ == "__main__":
    main()
