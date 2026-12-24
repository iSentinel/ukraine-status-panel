#!/usr/bin/env python3
"""Observe UART bytes; opening this USB adapter may reboot ESP32."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from time import monotonic

from loguru import logger


PATTERNS = {
    "late_frame": r"Native RGB frame completion was late",
    "hard_rgb_restart": r"Native RGB frame timeout confirmed",
    "flush_wait": r"LVGL_FLUSH_WAIT_PROFILE",
    "flush_submit": r"LVGL_FLUSH_SUBMIT_PROFILE",
    "transition": r"TRANSITION_PROFILE",
    "brownout": r"Brownout detector|brownout",
    "panic": r"Guru Meditation|panic'ed|abort\\(\\)",
    "watchdog": r"Task watchdog|Interrupt wdt timeout",
    "ota": r"OTA successful|ota.*reboot",
}


def arguments():
    """Require a fresh private evidence directory and bounded duration."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--duration", type=int, default=75)
    parser.add_argument(
        "--acknowledge-reset-risk", action="store_true",
        help="Explicitly permit serial open that may reboot the panel")
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if not args.acknowledge_reset_risk:
        parser.error("UART open may REBOOT ESP32; explicit --acknowledge-reset-risk required")
    if not 15 <= args.duration <= 180:
        parser.error("Duration must be between 15 and 180 seconds")
    if args.raw == args.summary or any(
            path.exists() or not path.parent.is_dir()
            for path in (args.raw, args.summary)):
        parser.error("Outputs must be distinct and new")
    return args



def require_serial():
    """Load pyserial only after the reset-risk opt-in has been checked."""
    try:
        import serial
    except ImportError as exc:
        raise SystemExit("pyserial unavailable; UART port was not opened") from exc
    return serial


def read_passively(port, duration, stream, serial_module):
    """Read serial bytes exclusively; deassert DTR/RTS before open."""
    uart = serial_module.Serial(port=None, baudrate=460800, timeout=0.4,
                         rtscts=False, dsrdtr=False, exclusive=True)
    uart.dtr = False
    uart.rts = False
    uart.port = port
    started = monotonic()
    count = 0
    try:
        uart.open()
        while monotonic() - started < duration and count < 1000000:
            data = uart.read(min(4096, 1000000 - count))
            if data:
                stream.write(data)
                count += len(data)
        return count, round(monotonic() - started, 3)
    finally:
        if uart.is_open:
            uart.close()


def summarize(raw, duration, observed):
    """Count only known diagnostic lines, without publishing raw logs."""
    text = raw.read_bytes().decode("utf-8", errors="replace")
    return {
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "status": "UART_CAPTURED_NOT_VISUAL_FLICKER_ACCEPTANCE",
        "baud": 460800,
        "requested_seconds": duration,
        "elapsed_seconds": observed,
        "bytes": raw.stat().st_size,
        "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
        "line_count": len(text.splitlines()),
        "diagnostic_counts": {
            name: len(re.findall(pattern, text, re.IGNORECASE))
            for name, pattern in PATTERNS.items()
        },
        "serial_write_calls": 0,
        "dtr_rts_asserted_by_script": False,
        "uart_open_may_reboot_esp32": True,
        "firmware_builds": 0,
        "ota_attempts": 0,
        "flicker_absence_proven": False,
        "human_visual_marker_available": False,
    }


def main():
    """Persist one private UART observation and fail without telemetry."""
    args = arguments()
    serial_module = require_serial()
    with args.raw.open("xb") as stream:
        count, elapsed = read_passively(args.port, args.duration, stream, serial_module)
        stream.flush()
    args.raw.chmod(0o600)
    report = summarize(args.raw, args.duration, elapsed)
    with args.summary.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    args.summary.chmod(0o600)
    logger.info("LCD_UART_PASSIVE=PASS bytes={} elapsed={}s counts={}",
                count, elapsed, report["diagnostic_counts"])


if __name__ == "__main__":
    main()
