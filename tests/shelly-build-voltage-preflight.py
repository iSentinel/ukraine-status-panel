#!/usr/bin/env python3
"""Read-only Shelly voltage gate before resource-heavy ESP32 QA builds."""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time
from urllib.request import build_opener, ProxyHandler

from loguru import logger


URL = "http://192.0.2.178/rpc/EM1.GetStatus?id=0"
NORMAL_MIN_V = 207.0
NORMAL_MAX_V = 253.0
MAX_WINDOW_SPREAD_V = 5.0
DEFAULT_SAMPLES = 12
DEFAULT_INTERVAL_SECONDS = 5


def classify(readings):
    """Allow build only for all fresh normal-band direct readings."""
    if len(readings) < 3:
        return "NO_GO_NOT_ENOUGH_SAMPLES"
    if not all(type(x) in (float, int) and
               math.isfinite(x) for x in readings):
        return "NO_GO_INVALID_VOLTAGE"
    critical_low = any(v <= 190.0 for v in readings)
    critical_high = any(v >= 255.0 for v in readings)
    if critical_low and critical_high:
        return "NO_GO_MIXED_CRITICAL_VOLTAGE"
    if critical_high:
        return "NO_GO_CRITICAL_HIGH_VOLTAGE"
    if critical_low:
        return "NO_GO_CRITICAL_LOW_VOLTAGE"
    warning_low = any(v <= NORMAL_MIN_V for v in readings)
    warning_high = any(v >= NORMAL_MAX_V for v in readings)
    if warning_low and warning_high:
        return "NO_GO_MIXED_WARNING_VOLTAGE"
    if warning_high:
        return "NO_GO_HIGH_VOLTAGE"
    if warning_low:
        return "NO_GO_LOW_VOLTAGE"
    if max(readings) - min(readings) > MAX_WINDOW_SPREAD_V:
        return "NO_GO_VOLATILE_NORMAL_VOLTAGE"
    return "GO_NORMAL_VOLTAGE_OBSERVED"


def unique_rpc_pairs(pairs):
    """Reject duplicate fields anywhere in Shelly read-only RPC JSON."""
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate Shelly RPC field")
        data[key] = value
    return data


def reject_rpc_constant(value):
    """Reject nonstandard NaN and Infinity, even in ignored fields."""
    raise ValueError("Nonfinite Shelly RPC JSON constant")


def finite_rpc_float(value):
    """Reject overflowed numeric exponents before extracting voltage."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Overflowed Shelly RPC number")
    return number


def read_voltage(opener):
    """Fetch only EM1.GetStatus, never Shelly configuration methods."""
    with opener.open(URL, timeout=5) as response:
        if response.status != 200:
            raise ValueError(f"Unexpected Shelly HTTP {response.status}")
        payload = response.read(4097)
    if len(payload) > 4096:
        raise ValueError("Oversized RPC payload")
    status = json.loads(
        payload, object_pairs_hook=unique_rpc_pairs,
        parse_constant=reject_rpc_constant,
        parse_float=finite_rpc_float)
    if type(status) is not dict:
        raise ValueError("Unexpected Shelly RPC response type")
    channel = status.get("id")
    if type(channel) is not int or channel != 0:
        raise ValueError("Unexpected Shelly measurement channel")
    value = status.get("voltage")
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("Voltage missing or invalid")
    return float(value)


def collect(samples, interval):
    """Collect direct values through a no-proxy read-only HTTP client."""
    opener = build_opener(ProxyHandler({}))
    readings = []
    for index in range(samples):
        readings.append(read_voltage(opener))
        if index + 1 < samples:
            time.sleep(interval)
    return readings


def build_evidence(args, readings, result, started, finished):
    """Build a bounded JSON record of one read-only voltage window."""
    spread = round(max(readings) - min(readings), 3) if readings else None
    return {
        "collection_started_monotonic_s": round(started, 3),
        "collection_finished_monotonic_s": round(finished, 3),
        "collection_elapsed_s": round(finished - started, 3),
        "utc": datetime.now(timezone.utc).isoformat(),
        "status": result,
        "voltages": readings,
        "normal_range_exclusive_v": [NORMAL_MIN_V, NORMAL_MAX_V],
        "max_allowed_window_spread_v": MAX_WINDOW_SPREAD_V,
        "requested_samples": args.samples,
        "sample_interval_seconds": args.interval_seconds,
        "nominal_observation_span_seconds": (
            args.samples - 1) * args.interval_seconds,
        "observed_window_spread_v": spread,
        "advisory_only": True,
        "mains_supply_to_server_verified": False,
        "device_settings_changed": False,
        "build_triggered": False,
    }


def main():
    """Write unique evidence and exit 2 for any unsafe or unknown state."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--interval-seconds", type=int,
                        default=DEFAULT_INTERVAL_SECONDS)
    args = parser.parse_args()
    if (not 3 <= args.samples <= 12 or
            not 1 <= args.interval_seconds <= 30):
        parser.error("Samples 3..12; interval 1..30 seconds")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new with an existing directory")
    started_monotonic = time.monotonic()
    try:
        readings = collect(args.samples, args.interval_seconds)
        result = classify(readings)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        readings = []
        result = "NO_GO_RPC_UNAVAILABLE"
        logger.warning("Shelly direct read failed: {}", type(exc).__name__)
    finished_monotonic = time.monotonic()
    record = build_evidence(args, readings, result,
                            started_monotonic, finished_monotonic)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2)
        stream.write("\n")
    logger.info("SHELLY_BUILD_VOLTAGE_GUARD={}", result)
    raise SystemExit(0 if result.startswith("GO_") else 2)


if __name__ == "__main__":
    main()
