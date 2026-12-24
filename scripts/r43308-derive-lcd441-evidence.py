#!/usr/bin/env python3
"""Derive same-version LCD baseline and diagnostic analysis from one raw trace."""

import argparse
from datetime import datetime
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts/r43308-rgb-trace-441-validation.py"


def digest(path: Path) -> str:
    """Hash exact read-only proof without changing existing evidence."""
    return sha256(path.read_bytes()).hexdigest()


def load_validator():
    """Use the stricter raw-trace semantic validator as the sole parser."""
    spec = importlib.util.spec_from_file_location("lcd441_validator", VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify(trace: Path, checked: Path, before: Path, after: Path) -> dict:
    """Bind 600s telemetry and both device identity readbacks to .441."""
    module = load_validator()
    direct = module.analyse(module.read(trace), "0.115.441-dev")
    receipt = json.loads(checked.read_text())
    identities = (json.loads(before.read_text()),
                  json.loads(after.read_text()))
    if (direct["status"] != receipt["status"]
            or direct["sample_count"] != receipt["sample_count"]
            or direct["capture_seconds"] != receipt["capture_seconds"]
            or direct["ranges"] != receipt["ranges"]
            or receipt["trace_sha256"] != digest(trace)):
        raise ValueError("Raw .441 trace does not match its saved validation")
    if any(item.get("version") != "0.115.441-dev" for item in identities):
        raise ValueError("Panel version differs at capture boundaries")
    return direct


def documents(trace: Path, values: dict) -> tuple:
    """Never confuse RGB activity counters with LCD frame completion."""
    common = {
        "trace_sha256": digest(trace),
        "source": "version_bound_native_api_readonly",
        "hardware_visual_accepted": False,
        "uart_same_version_available": False,
        "frame_confirmation_trace_available": False,
    }
    baseline = {
        **common, "physical_panel_version": "0.115.441-dev",
        "sample_count": values["sample_count"],
        "capture_seconds": values["capture_seconds"],
        "max_gap_s": values["max_gap_seconds"],
        "page_indices": values["unique_page_indices"],
        "lcd_frame_completion_counters_installed": False,
        "physical_lcd_visual_flicker_accepted": False,
    }
    analysis = {
        **common, "version": "0.115.441-dev",
        "status": "READONLY_RGB_DIAGNOSTIC_CAPTURE_NOT_OPTICAL_ACCEPTANCE",
        "capture_completed": True,
        "sample_count": values["sample_count"],
        "elapsed_seconds": values["capture_seconds"],
        "max_sample_gap_seconds": values["max_gap_seconds"],
        "metrics": values["ranges"],
        "page_indices": values["unique_page_indices"],
        "optical_flicker_undetermined": True,
    }
    return baseline, analysis


def main() -> None:
    """Write two new source-bound documents without device access or OTA."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("trace", "validation", "before", "after"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    directory = args.output_dir
    if directory.exists() or not directory.parent.is_dir():
        parser.error("Output directory must be new with an existing parent")
    source = verify(args.trace, args.validation, args.before, args.after)
    baseline, analysis = documents(args.trace, source)
    directory.mkdir()
    for name, value in (("baseline-441.json", baseline),
                        ("analysis-441.json", analysis)):
        (directory / name).write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    logger.info("R43308_EPOCH441_ANALYSIS=PASS samples={} "
                "optical=NO_GO ota=0", source["sample_count"])


if __name__ == "__main__":
    main()
