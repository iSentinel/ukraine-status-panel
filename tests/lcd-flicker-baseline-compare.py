#!/usr/bin/env python3
"""Compare read-only LCD telemetry baselines without visual conclusions."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from statistics import median
from types import ModuleType

from loguru import logger


ROOT = Path(__file__).resolve().parent
ANALYZER = ROOT / "lcd-flicker-trace-analyze.py"
REQUIRED = ("Uptime", "Free Heap", "Free PSRAM", "Wi-Fi RSSI",
            "Panel Loop Stack Headroom", "Alert Accepted Frames",
            "Alert Rejected Frames", "Alert Data Age")


def load_reader() -> ModuleType:
    """Reuse the strict chronological and schema validation."""
    spec = spec_from_file_location("usp_lcd_trace", ANALYZER)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measurements(samples: list[dict], name: str) -> list[float]:
    """Require a finite metric in every row, with fresh cache values."""
    values = []
    for sample in samples:
        value = sample["values"].get(name)
        age = sample["age_s"].get(name)
        if type(value) not in (int, float) or not -1e100 <= value <= 1e100:
            raise ValueError(f"Missing or non-finite {name}")
        if type(age) not in (int, float) or not 0 <= age <= 30:
            raise ValueError(f"Stale or missing {name}")
        values.append(value)
    return values


def metric_profile(samples: list[dict], name: str) -> dict:
    """Summarize observed minima, drift and within-trace drop."""
    values = measurements(samples, name)
    return {
        "minimum": round(min(values), 3),
        "maximum": round(max(values), 3),
        "median": round(median(values), 3),
        "last_minus_first": round(values[-1] - values[0], 3),
        "max_adjacent_drop": round(max(
            (max(0, a - b) for a, b in zip(values, values[1:])),
            default=0), 3),
    }


def verify_trace(module: ModuleType, path: Path) -> tuple:
    """Reject incomplete captures, wrong version and resets."""
    parsed, digest = module.read_trace_snapshot(path)
    meta, samples, times, completed, interrupted = parsed
    if meta.get("version") != "0.115.415-dev" or not completed:
        raise ValueError("Expected a completed installed .415 capture")
    if interrupted or len(samples) < 3:
        raise ValueError("Trace interrupted or too short")
    uptimes = measurements(samples, "Uptime")
    if any(b < a for a, b in zip(uptimes, uptimes[1:])):
        raise ValueError("Panel rebooted during capture")
    for name in REQUIRED:
        measurements(samples, name)
    gaps = [(b - a).total_seconds()
            for a, b in zip(times, times[1:])]
    return samples, round(max(gaps, default=0), 3), digest


def analyze(offline_path: Path, online_path: Path) -> dict:
    """Compare captures but never infer physical LCD behavior."""
    module = load_reader()
    offline, offline_gap, offline_sha = verify_trace(module, offline_path)
    online, online_gap, online_sha = verify_trace(module, online_path)
    if offline_sha == online_sha:
        raise ValueError("Identical telemetry cannot establish two baselines")
    metrics = {}
    for name in REQUIRED:
        former = metric_profile(offline, name)
        latter = metric_profile(online, name)
        metrics[name] = {
            "offline": former,
            "online": latter,
            "median_online_minus_offline": round(
                latter["median"] - former["median"], 3),
        }
    return {
        "status": "BASELINE_COMPARISON_ONLY",
        "version": "0.115.415-dev",
        "offline_samples": len(offline),
        "online_samples": len(online),
        "offline_max_gap_s": offline_gap,
        "online_max_gap_s": online_gap,
        "metrics": metrics,
        "source_sha256": {
            "offline": offline_sha,
            "online": online_sha,
        },
        "visual_flicker_confirmed": False,
        "visual_flicker_excluded": False,
        "shelly_state_inferred_from_trace": False,
        "device_contacted": False,
    }


def main() -> int:
    """Save comparison only; leave raw captured traces intact."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", required=True, type=Path)
    parser.add_argument("--online", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if (not args.offline.is_file() or not args.online.is_file()
            or args.offline == args.online or args.output.exists()
            or not args.output.parent.is_dir()):
        parser.error("Need two different existing traces and a new output")
    try:
        result = analyze(args.offline, args.online)
        load_reader().publish_report(args.output, result)
    except (OSError, ValueError, RecursionError):
        logger.error("LCD_BASELINE_COMPARE=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_BASELINE_COMPARE=PASS samples={}/{} no_visual_claim",
                result["offline_samples"], result["online_samples"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
