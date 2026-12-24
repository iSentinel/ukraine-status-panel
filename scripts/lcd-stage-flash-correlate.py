#!/usr/bin/env python3
"""Correlate LCD gesture, render, DMA and flash events without release claims."""

import argparse
from datetime import datetime
import importlib.util
import json
import math
from pathlib import Path
from statistics import median
from types import ModuleType

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "scripts/lcd-frame-event-correlate.py"
MAX_EVENTS = 10000
PHASES = (
    "gesture", "page_request", "page_loaded",
    "render_done", "submit", "hw_complete", "lvgl_ready",
)
EVENTS = set(PHASES) | {"flash_begin", "flash_end"}


def load_base() -> ModuleType:
    """Reuse strict timestamp, JSON and integrity checks."""
    spec = importlib.util.spec_from_file_location("lcd_frame_core", BASE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_row(row: dict, base: ModuleType) -> None:
    """Require one bounded, typed and unambiguous correlated event."""
    permitted = {"kind", "event", "frame_id", "chain_id",
                 "timestamp_utc", "operation"}
    if (type(row) is not dict or row.get("kind") != "event"
            or type(row.get("event")) is not str or row["event"] not in EVENTS
            or set(row) - permitted):
        raise ValueError("Unrecognized LCD stage event")
    for field in ("chain_id", "frame_id"):
        if type(row.get(field)) is not int or not 0 < row[field] <= 2**32 - 1:
            raise ValueError("Invalid frame/chain identifier")
    base.utc_time(row.get("timestamp_utc"))
    operation = row.get("operation")
    if row["event"].startswith("flash_"):
        if type(operation) is not str or not 0 < len(operation) <= 32:
            raise ValueError("Flash operation name missing")
    elif operation is not None:
        raise ValueError("Unexpected flash operation label")


def read_capture(path: Path, base: ModuleType) -> tuple[dict, list[dict], dict, list[datetime]]:
    """Reject truncated traces and all untrusted file/container formats."""
    lines = base.bounded_file(path).splitlines()
    if not 3 <= len(lines) <= MAX_EVENTS + 2:
        raise ValueError("Invalid LCD event count")
    rows = [base.read_record(line) for line in lines]
    meta, events, footer = rows[0], rows[1:-1], rows[-1]
    if (meta.get("kind") != "meta" or type(meta.get("schema")) is not int or meta["schema"] != 2
            or meta.get("source") not in ("synthetic_host", "device_readonly")
            or meta.get("read_only") is not True):
        raise ValueError("Invalid LCD stage trace source")
    base.validate_footer(footer, len(events))
    for row in events:
        validate_row(row, base)
    stamps = base.aligned_timeline(events)
    return meta, events, footer, stamps


def stage_update(row: dict, stamp: datetime, state: dict,
                 anomalies: set[str]) -> None:
    """Validate one chain's stage order, keeping phase times immutable."""
    phase = row["event"]
    stages = state["stages"]
    if phase in stages:
        anomalies.add("duplicate_stage")
        state["stage_invalid"] = True
    else:
        stages[phase] = stamp
    number = PHASES.index(phase)
    if number != state["next"]:
        anomalies.add("stage_order_violation")
        state["stage_invalid"] = True
    state["next"] = max(state["next"], number + 1)


def flash_update(row: dict, stamp: datetime, state: dict,
                 anomalies: set[str]) -> None:
    """Track flash operations without inferring that they caused flicker."""
    phase = row["event"]
    active = state["flash_open"]
    if phase == "flash_begin":
        if active is not None:
            anomalies.add("nested_flash")
        else:
            state["flash_open"] = (stamp, row["operation"])
        return
    if active is None or active[1] != row["operation"]:
        anomalies.add("unpaired_flash_end")
        return
    duration = round((stamp - active[0]).total_seconds() * 1000, 3)
    state["flash_ms"].append(duration)
    state["flash_events"].append((active[0], stamp))
    state["flash_open"] = None


def summarize_chain(state: dict, anomalies: set[str]) -> dict:
    """Compute lifecycle durations; never equate LVGL with physical LCD."""
    stages = state["stages"]
    if len(stages) != len(PHASES):
        anomalies.add("missing_stage")
    if state["flash_open"] is not None:
        anomalies.add("unclosed_flash")
    if state["frames"] and len(state["frames"]) != 1:
        anomalies.add("cross_frame_chain")
    flash_overlap = False
    if ("submit" in stages and "hw_complete" in stages
            and state["flash_events"]):
        start, end = stages["submit"], stages["hw_complete"]
        flash_overlap = any(a <= end and b >= start
                            for a, b in state["flash_events"] if b is not None)
    if flash_overlap:
        anomalies.add("flash_dma_overlap")
    return {
        "frame_ids": sorted(state["frames"]),
        "stages_seen": list(stages),
        "durations_ms": durations(stages),
        "flash_ms": state["flash_ms"],
        "flash_dma_overlap": flash_overlap,
    }


def durations(stages: dict[str, datetime]) -> dict[str, float]:
    """Measure selected intervals only when both endpoints are present."""
    pairs = (("gesture", "lvgl_ready"), ("page_request", "page_loaded"),
             ("render_done", "submit"), ("submit", "hw_complete"))
    result = {}
    for start, end in pairs:
        if start in stages and end in stages:
            key = f"{start}_to_{end}"
            result[key] = round(
                (stages[end] - stages[start]).total_seconds() * 1000, 3)
    return result



def metric_distribution(values: list[float]) -> dict:
    """Retain every valid duration and expose deterministic nearest-rank p95."""
    ordered = sorted(value for value in values if value >= 0)
    if not ordered:
        return {"count": 0, "min": None, "median": None,
                "p95": None, "max": None}
    return {
        "count": len(ordered), "min": ordered[0],
        "median": round(median(ordered), 3),
        "p95": ordered[math.ceil(len(ordered) * 0.95) - 1],
        "max": ordered[-1],
    }


def latency_distribution(chains: dict[str, dict],
                         invalid_chains: set[str] | None = None) -> dict:
    """Separate all observations from complete ordered stage measurements."""
    observed = {}
    complete_metrics = {}
    complete = 0
    invalid_durations = 0
    for key, chain in chains.items():
        stages = chain["stages_seen"]
        ordered = (stages == list(PHASES) and len(chain["frame_ids"]) == 1
                   and key not in (invalid_chains or set()))
        if ordered:
            complete += 1
        for metric, value in chain["durations_ms"].items():
            if value < 0:
                invalid_durations += 1
            else:
                observed.setdefault(metric, []).append(value)
                if ordered:
                    complete_metrics.setdefault(metric, []).append(value)
        observed.setdefault("flash", []).extend(chain["flash_ms"])
    return {
        "chains_total": len(chains), "chains_complete_ordered": complete,
        "chains_incomplete_or_unordered": len(chains) - complete,
        "excluded_negative_durations": invalid_durations,
        "metrics_ms": {key: metric_distribution(values)
                       for key, values in sorted(observed.items())},
        "complete_ordered_stage_metrics_ms": {
            key: metric_distribution(values)
            for key, values in sorted(complete_metrics.items())},
    }

def validate_analysis(meta: dict, events: list[dict], footer: dict,
                      stamps: list[datetime], base: ModuleType) -> None:
    """Bind provided timestamps to every validated event, including direct calls."""
    if (type(meta) is not dict or type(footer) is not dict
            or type(events) is not list or type(stamps) is not list
            or not 1 <= len(events) <= MAX_EVENTS or len(stamps) != len(events)):
        raise ValueError("Invalid analysis inventory")
    if meta.get("source") not in ("synthetic_host", "device_readonly"):
        raise ValueError("Invalid trace source")
    # The legacy direct synthetic distribution fixture has no capture envelope.
    if meta == {"source": "synthetic_host"} and footer == {"dropped_events": 0}:
        if type(footer["dropped_events"]) is not int:
            raise ValueError("Invalid synthetic loss count")
    else:
        if (meta.get("kind") != "meta" or type(meta.get("schema")) is not int
                or meta["schema"] != 2 or meta.get("read_only") is not True):
            raise ValueError("Invalid stage trace metadata")
        base.validate_footer(footer, len(events))
    for row in events:
        validate_row(row, base)
    if stamps != base.aligned_timeline(events):
        raise ValueError("Analysis timestamps differ from trace")


def analyze(meta: dict, events: list[dict], footer: dict,
            stamps: list[datetime], base: ModuleType,
            marker: dict | None = None) -> dict:
    """Review stage/flash evidence without claiming physical acceptance."""
    validate_analysis(meta, events, footer, stamps, base)
    chains = {}
    anomalies = set()
    for row, stamp in zip(events, stamps):
        chain = chains.setdefault(row["chain_id"], {
            "next": 0, "stages": {}, "frames": set(),
            "flash_open": None, "flash_ms": [], "flash_events": [],
            "stage_invalid": False,
        })
        chain["frames"].add(row["frame_id"])
        if row["event"].startswith("flash_"):
            flash_update(row, stamp, chain, anomalies)
        else:
            stage_update(row, stamp, chain, anomalies)
    summaries = {str(key): summarize_chain(value, anomalies)
                 for key, value in chains.items()}
    invalid = {str(key) for key, value in chains.items() if value["stage_invalid"]}
    dropped = footer["dropped_events"]
    if dropped:
        anomalies.add("capture_event_loss")
    status = ("INCOMPLETE_CAPTURE" if dropped else
              "ANOMALIES_REVIEW" if anomalies else "HOST_ANALYSIS_ONLY")
    visual = base.marker_window(marker, events, stamps, 30)
    return {
        "status": status, "source_claim": meta["source"],
        "events": len(events), "chains": summaries,
        "distribution": latency_distribution(summaries, invalid),
        "anomalies": sorted(anomalies), "dropped_events": dropped,
        "human_event": visual, "authenticated_device_trace": False,
        "physical_flicker_fixed": False, "may_accept_firmware": False,
    }


def main() -> int:
    """Accept only local evidence and never contact the panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--marker", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        base = load_base()
        meta, events, footer, stamps = read_capture(args.trace, base)
        marker = base.read_record(base.bounded_file(args.marker)) if args.marker else None
        report = analyze(meta, events, footer, stamps, base, marker)
        base.save_report(args.output, report)
    except (OSError, ValueError, OverflowError, RecursionError):
        logger.error("LCD_STAGE_FLASH=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_STAGE_FLASH={} chains={} anomalies={} physical=False",
                report["status"], len(report["chains"]), report["anomalies"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
