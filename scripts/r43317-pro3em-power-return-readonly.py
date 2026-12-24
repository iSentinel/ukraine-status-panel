#!/usr/bin/env python3
"""Observe three-phase Shelly voltage after mains restoration using GET only."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen

from loguru import logger


EXPECTED_MODEL = "SPEM-003CEBEU63"
URL = "http://192.0.2.176/rpc/"


def arguments():
    """Restrict observation duration and require a new evidence file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    if not 2 <= args.samples <= 20 or not 5 <= args.interval <= 120:
        parser.error("Require 2..20 samples and 5..120 second interval")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new with an existing parent directory")
    return args


def get(path: str) -> dict:
    """Issue a GET RPC only, with a short socket timeout."""
    req = Request(URL + path, method="GET")
    with urlopen(req, timeout=8) as stream:
        if stream.status != 200:
            raise ValueError("Shelly GET returned non-200 HTTP status")
        data = stream.read(16 * 1024)
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("Shelly response was not a JSON object")
    return value


def finite(value: object, kind: str) -> float:
    """Reject numeric-looking strings and non-finite meter readings."""
    if type(value) not in (float, int):
        raise ValueError("Non-numeric " + kind)
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Invalid " + kind)
    return number


def observation(status: dict) -> dict:
    """Capture only phase metrics needed for voltage and CT safety review."""
    result = {"kind": "sample",
              "timestamp_utc": datetime.now(timezone.utc).isoformat()}
    for phase in "abc":
        result[phase] = {}
        for name in ("voltage", "freq", "current",
                     "act_power", "aprt_power", "pf"):
            raw = status.get(f"{phase}_{name}")
            result[phase][name] = finite(raw, f"{phase}_{name}")
    result["user_calibrated_phase"] = status.get("user_calibrated_phase")
    return result


def write(file, row: dict) -> None:
    """Durably append one bounded JSONL record."""
    file.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    file.flush()


def collect(args) -> None:
    """Preserve device identity and samples without writes or calibration."""
    device = get("Shelly.GetDeviceInfo")
    if device.get("model") != EXPECTED_MODEL:
        raise ValueError("Unexpected Shelly hardware model")
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        write(file, {"kind": "meta", "source": "read_only_http_get",
                     "model": EXPECTED_MODEL, "samples_requested": args.samples,
                     "interval_seconds": args.interval, "release_go": False})
        started = time.monotonic()
        for index in range(args.samples):
            write(file, observation(get("EM.GetStatus?id=0")))
            logger.info("SHELLY_READONLY_SAMPLE={} of {}",
                        index + 1, args.samples)
            if index + 1 < args.samples:
                deadline = started + (index + 1) * args.interval
                time.sleep(max(0.0, deadline - time.monotonic()))
        write(file, {"kind": "summary", "samples": args.samples,
                     "status": "MEASURED_NOT_CT_CALIBRATION",
                     "device_writes": 0, "release_go": False})
        file.flush()
        os.fsync(file.fileno())
    logger.info("SHELLY_POWER_RETURN=PASS samples={} sha256={}",
                args.samples, sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    collect(arguments())
