#!/usr/bin/env python3
"""Report Shelly factory-reset host drift without changing device settings."""

import argparse
import json
from pathlib import Path
import re

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def arguments():
    """Accept the known live host and a new evidence filename."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=(
        ROOT / "firmware/ukraine-status-panel.yaml"))
    parser.add_argument("--active-host", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict", action="store_true",
                        help="Return 2 if the source host is mismatched")
    args = parser.parse_args()
    if not args.source.is_file() or not args.output.parent.is_dir():
        parser.error("Source and output directory must exist")
    if args.output.exists():
        parser.error("Output must not exist")
    return args


def extract_host(block):
    """Limit the search to the Shelly Host text component's YAML block."""
    match = re.search(r"(?m)^\s{4}id: web_shelly_host\s*$", block)
    if match is None:
        raise ValueError("Shelly host entity not found")
    subsection = block[match.end():].split("\n  - platform:", 1)[0]
    configured = re.search(r'(?m)^\s+initial_value:\s*"([^"]*)"', subsection)
    restored = re.search(r"(?m)^\s+restore_value:\s*(true|false)", subsection)
    if configured is None or restored is None:
        raise ValueError("Incomplete Shelly host persistence config")
    return configured.group(1), restored.group(1) == "true"


def analyze(content, active_host):
    """Flag stale factory-reset value; do not infer the running host."""
    initial, restored = extract_host(content)
    if not active_host.strip():
        raise ValueError("Active host is required")
    drift = initial != active_host
    return {
        "status": ("FACTORY_RESET_HOST_DRIFT_OPEN" if drift
                   else "INITIAL_VALUE_MATCHES_ACTIVE_HOST"),
        "initial_value": initial, "active_host": active_host,
        "restore_value": restored, "factory_reset_drift": drift,
        "reset_performed": False, "source_modified": False,
        "device_contacted": False,
        "future_release_safe_host_policy_accepted": False,
    }


def main():
    """Write non-overwriting diagnostic evidence for future release QA."""
    args = arguments()
    try:
        report = analyze(args.source.read_text(), args.active_host)
    except ValueError as error:
        logger.error("SHELLY_HOST_RESET_AUDIT=FAIL {}", error)
        raise SystemExit(2) from None
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    logger.info("SHELLY_HOST_RESET_AUDIT={} source={} active={}",
                report["status"], report["initial_value"],
                report["active_host"])
    if args.strict and report["factory_reset_drift"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
