#!/usr/bin/env python3
"""Audit ESP32 RGB page-index sampling without declaring scanout acceptance."""

import argparse
from datetime import datetime
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
import os
from pathlib import Path
import re
from types import ModuleType

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_YAML = ROOT / "firmware/ukraine-status-panel-physical-candidate-0.115.422-dev.yaml"
MODEL_PATH = ROOT / "tests/lcd-rgb-counter-timeline.py"
SENSOR = 'name: "LCD Logical Page Index"'


def period_from_bytes(raw: bytes) -> float:
    """Read a uniquely named numeric sensor refresh period from production YAML."""
    lines = raw.decode("utf-8").splitlines()
    indexes = [number for number, line in enumerate(lines)
               if line.strip() == SENSOR]
    if len(indexes) != 1:
        raise ValueError("Page-index sensor missing or ambiguous in YAML")
    index = indexes[0]
    nearby = lines[index:index + 9]
    periods = [line.strip() for line in nearby
               if line.strip().startswith("update_interval:")]
    if len(periods) != 1:
        raise ValueError("Page-index sensor refresh interval missing")
    match = re.fullmatch(r"update_interval:\s*(\d+)(ms|s)", periods[0])
    if match is None:
        raise ValueError("Unsupported page-index refresh interval")
    period = int(match[1]) / (1000 if match[2] == "ms" else 1)
    if not 0.01 <= period <= 3600:
        raise ValueError("Unsafe page-index refresh period")
    return period


def source_snapshot(path: Path) -> bytes:
    """Read bounded YAML using the existing pinned regular-file reader."""
    spec = spec_from_file_location(
        "usp_observability_source", ROOT / "tests/lcd-session-compare.py")
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    return reader.read_source(path, maximum=1000000)


def source_period(path: Path) -> float:
    """Preserve the source-period interface with bounded input."""
    return period_from_bytes(source_snapshot(path))


def load_timeline() -> ModuleType:
    """Import the strict existing RGB JSONL validator, not a new parser."""
    spec = spec_from_file_location("usp_rgb_observability_base", MODEL_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def samples_report(model: ModuleType, raw: bytes,
                   expected_version: str) -> tuple[dict, list[datetime]]:
    """Require a complete pinned-version authentic-format telemetry trace."""
    meta, samples = model.parse_bytes(raw)
    if (meta.get("version") != expected_version
            or meta.get("read_only") is not True
            or meta.get("source") != "native_api_readonly"):
        raise ValueError("Wrong RGB trace version or source")
    if len(samples) < 2:
        raise ValueError("Two real samples are needed for cadence analysis")
    timeline = model.analyze(meta, samples)
    if timeline["anomalies"]:
        raise ValueError("RGB task counter decreased during observation")
    return timeline, [model.parse_timestamp(row) for row in samples]


def classify(timeline: dict) -> str:
    """Never turn sampled state changes into visual LCD frame acceptance."""
    if timeline["logical_page_changes"] == 0:
        return "NO_GO_PAGE_TRANSITIONS_NOT_OBSERVED"
    if timeline["status"] != "COUNTERS_STABLE_NOT_VISUAL_ACCEPTANCE":
        return "NO_GO_RGB_COUNTER_CHANGED"
    return "OBSERVED_SAMPLED_PAGES_HUMAN_REVIEW_REQUIRED"


def inspect_trace(path: Path, yaml_path: Path, expected_version: str) -> dict:
    """Report source alias risk and a practical minimum manual dwell time."""
    model = load_timeline()
    trace_raw = model.source_bytes(path)
    yaml_raw = source_snapshot(yaml_path)
    timeline, stamps = samples_report(model, trace_raw, expected_version)
    period = period_from_bytes(yaml_raw)
    gaps = [(later - earlier).total_seconds()
            for earlier, later in zip(stamps, stamps[1:])]
    if not gaps or any(not math.isfinite(gap) or gap <= 0 for gap in gaps):
        raise ValueError("RGB trace timestamps are nonmonotonic")
    max_gap = max(gaps)
    minimum = math.ceil((period + max_gap + 2) / 5) * 5
    return {
        "status": classify(timeline), "firmware_version": expected_version,
        "page_sensor_refresh_seconds": period,
        "rgb_capture_max_sample_gap_seconds": round(max_gap, 3),
        "minimum_manual_page_dwell_seconds": max(5, minimum),
        "sample_count": timeline["sample_count"],
        "observed_page_changes": timeline["logical_page_changes"],
        "fast_aba_can_be_aliased": True,
        "all_page_actions_observed": False,
        "logical_state_is_not_physical_scanout": True,
        "human_visual_acceptance": False,
        "source_yaml_sha256": sha256(yaml_raw).hexdigest(),
        "trace_sha256": sha256(trace_raw).hexdigest(),
        "physical_device_contacted": False,
    }


def arguments() -> argparse.Namespace:
    """Require existing source, captured trace and exclusive output file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-yaml", type=Path, default=DEFAULT_YAML)
    parser.add_argument("--expected-version", default="0.115.422-dev")
    args = parser.parse_args()
    if (not args.input.is_file() or args.input.is_symlink()
            or not args.source_yaml.is_file()
            or args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Require local source/trace and unused output filename")
    return args


def publish_report(path: Path, report: dict) -> None:
    """Publish one private report without overwriting existing evidence."""
    raw = (json.dumps(report, ensure_ascii=False, indent=2,
                      allow_nan=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def main() -> int:
    """Write a fail-closed analysis; successful execution is not a release PASS."""
    args = arguments()
    try:
        result = inspect_trace(args.input, args.source_yaml,
                               args.expected_version)
        publish_report(args.output, result)
    except (OSError, ValueError, RecursionError, OverflowError):
        logger.error("RGB_OBSERVABILITY=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("RGB_OBSERVABILITY={} samples={} changes={} dwell={}s",
                result["status"], result["sample_count"],
                result["observed_page_changes"],
                result["minimum_manual_page_dwell_seconds"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
