#!/usr/bin/env python3
"""Verify that an offline Shelly never presents stale mains voltage on LCD.

Reads an existing physical API evidence JSON file. Does not poll hardware,
modify device settings or claim an outage cause from device unavailability.
"""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


def require(condition, message):
    """Reject stale or misleading power telemetry."""
    if not condition:
        raise ValueError(message)


def check_offline(report):
    """Require an offline sample and unavailable values throughout the UI."""
    require(report.get("version") == "0.115.415-dev",
            "Unexpected installed firmware")
    values = report.get("values", {})
    require(values.get("Shelly Status") == "OFFLINE",
            "Expected disconnected Shelly diagnostic")
    for name, value in values.items():
        if name.startswith("Shelly CH") and "Voltage" in name:
            require(value is None, f"Stale voltage reported: {name}")
    require(report.get("mains_voltage") is None, "Mains voltage must be null")
    require(report.get("expected_header_text") == "--",
            "Offline header must display unavailable voltage")
    require(report.get("header_live_sample") is False,
            "Offline header may not claim a live sample")
    require(report.get("qualified") is False,
            "Offline hardware may not be qualified")
    require(report.get("reason") == "SHELLY_NOT_CONNECTED",
            "Incorrect disconnect reason")
    require(report.get("custom_actions_called") is False,
            "Read-only evidence expected")
    return True


def reject_mutations(report):
    """Prove the checker refuses stale or fictitious live measurements."""
    cases = (
        ("Shelly CH0 Voltage", 225.0, "values"),
        ("mains_voltage", 225.0, None),
        ("expected_header_text", "225 В", None),
        ("header_live_sample", True, None),
        ("qualified", True, None),
    )
    for field, value, group in cases:
        changed = deepcopy(report)
        target = changed[group] if group else changed
        target[field] = value
        try:
            check_offline(changed)
        except ValueError:
            continue
        raise ValueError(f"Unsafe offline fixture was accepted: {field}")
    return len(cases)


def arguments():
    """Accept physical read-only evidence and optional exclusive report path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readback", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main():
    """Check actual evidence and five injected failures without device I/O."""
    args = arguments()
    data = args.readback.read_bytes()
    evidence = json.loads(data)
    check_offline(evidence)
    negative = reject_mutations(evidence)
    summary = {
        "status": "PASS_OFFLINE_NO_STALE_VOLTAGE",
        "firmware": evidence["version"],
        "shelly_status": "OFFLINE",
        "header": "--",
        "negative_cases": negative,
        "physical_readback_sha256": sha256(data).hexdigest(),
        "network_contact": False,
        "production_modified": False,
    }
    if args.output:
        with args.output.open("x") as stream:
            json.dump(summary, stream, indent=2)
            stream.write("\n")
    logger.info("SHELLY_OFFLINE_HEADER=PASS negative_cases={}", negative)


if __name__ == "__main__":
    main()
