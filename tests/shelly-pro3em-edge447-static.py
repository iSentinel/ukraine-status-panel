#!/usr/bin/env python3
"""Verify the isolated .447 display-notification and three-phase contract."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/ukraine-status-panel-pro3em-edge-preview-0.115.447-dev.yaml"
COMPONENT = ROOT / "components/usp_shelly_pro3em_edge"
OLD = ROOT / "artifacts/review433-pro3em-fresh446-20261118/software-evidence.json"


def validate(source: str, yaml: str, helper: str) -> None:
    """Reject old RPCs, notification loss, and automatic startup."""
    for needle in (
        "usp_shelly_pro3em_edge:",
        "firmware_version: \"0.115.447-dev\"",
        'initial_value: "192.0.2.176"',
        "restore_mode: ALWAYS_OFF",
        "      - \"L3\"",
        "script.execute: refresh_shelly_power_ui",
    ):
        if needle not in yaml:
            raise ValueError("Invalid preview YAML: " + needle)
    for needle in (
        "SPEM-003CEBEU63", '"Shelly.GetDeviceInfo"',
        '"EM.GetStatus?id=0"', "!unique_json_keys(body)",
        "const bool fresh = this->snapshot().complete;",
        "this->last_ui_fresh_.exchange(fresh)",
        "should_notify_ui(pending, previous, fresh)",
    ):
        if needle not in source:
            raise ValueError("Invalid Pro3EM C++: " + needle)
    if "previous_fresh != current_fresh" not in helper:
        raise ValueError("Missing stale UI edge notification")
    if "EM1.GetStatus" in source or "HTTP_METHOD_POST" in source:
        raise ValueError("Unsafe legacy transport present")


def prior_446_immutable() -> None:
    """Compare old source byte hashes against previously saved evidence."""
    previous = json.loads(OLD.read_text())
    paths = (
        ("firmware/ukraine-status-panel-pro3em-fresh-preview-0.115.446-dev.yaml",
         "source_sha256"),
        ("components/usp_shelly_pro3em_fresh/shelly_pro3em_client.cpp",
         "component_cpp_sha256"),
    )
    for name, key in paths:
        actual = sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != previous[key]:
            raise ValueError("Previously validated .446 was modified")


def negative_checks(source: str, yaml: str, helper: str) -> int:
    """Ensure single missing protections fail rather than silently pass."""
    variants = (
        (source.replace('"EM.GetStatus?id=0"', '"EM1.GetStatus?id=0"'),
         yaml, helper),
        (source.replace("should_notify_ui(pending, previous, fresh)",
                        "bool(pending)"), yaml, helper),
        (source.replace("!unique_json_keys(body)", "false"), yaml, helper),
        (source, yaml.replace("restore_mode: ALWAYS_OFF",
                              "restore_mode: RESTORE_DEFAULT_ON"), helper),
        (source, yaml, helper.replace(
            "previous_fresh != current_fresh",
            "previous_fresh == current_fresh")),
    )
    for item in variants:
        try:
            validate(*item)
        except ValueError:
            continue
        raise AssertionError("Unsafe candidate mutation was accepted")
    return len(variants)


def main() -> None:
    """Run offline checks only; never call the meter or panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source = (COMPONENT / "shelly_pro3em_client.cpp").read_text()
    yaml = YAML.read_text()
    helper = (COMPONENT / "pro3em_freshness.h").read_text()
    validate(source, yaml, helper)
    prior_446_immutable()
    rejected = negative_checks(source, yaml, helper)
    logger.info("PRO3EM_447_EDGE_STATIC=PASS mutations={} old446_preserved=1",
                rejected)


if __name__ == "__main__":
    main()
