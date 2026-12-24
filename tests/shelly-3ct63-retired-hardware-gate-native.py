#!/usr/bin/env python3
"""Fail closed on retired EM-50 fallback in an unqualified 3CT63 release."""

import argparse
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / ".work-state/shelly-pro3em-3ct63-candidate.json"
MANIFEST = ROOT / ".work-state/active-firmware-release.json"
STATE = ROOT / ".work-state/firmware-progress.json"
RETIRED_HOST = "192.0.2.179"


def validate(registry: dict, firmware: str, release_allowed: bool) -> bool:
    """Check owner inventory before permitting a future release."""
    if registry.get("owner_reported_ip") != "192.0.2.176":
        raise ValueError("Unexpected new meter address")
    if registry.get("em50_hardware_status") != "REMOVED_BY_OWNER":
        raise ValueError("Legacy inventory not retired")
    if registry.get("legacy_live_fallback_allowed") is not False:
        raise ValueError("Retired EM-50 fallback not forbidden")
    if registry.get("legacy_em50_history_retained") is not True:
        raise ValueError("Historical data protection missing")
    if registry.get("power_state_owner_report") != "ON":
        if release_allowed:
            raise ValueError("Release allowed without power confirmation")
    if RETIRED_HOST in firmware and release_allowed:
        raise ValueError("Release still references retired meter address")
    if (registry.get("device_identity_verified") is not True
            or registry.get("phase_data_verified") is not True):
        if release_allowed:
            raise ValueError("Unqualified 3CT63 firmware release")
    return RETIRED_HOST in firmware


def negative_tests(registry: dict, firmware: str) -> int:
    """Prove that unsafe ownership and premature release are rejected."""
    variants = [
        dict(registry, legacy_live_fallback_allowed=True),
        dict(registry, em50_hardware_status="ACTIVE"),
        dict(registry, legacy_em50_history_retained=False),
        dict(registry, owner_reported_ip="192.0.2.179"),
    ]
    for changed in variants:
        try:
            validate(changed, firmware, False)
        except ValueError:
            continue
        raise AssertionError("Unsafe legacy inventory accepted")
    try:
        validate(registry, firmware, True)
    except ValueError:
        return len(variants) + 1
    raise AssertionError("Premature 3CT63 release accepted")


def main() -> None:
    """Validate local state and fixture mutations without network calls."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    registry = json.loads(REGISTRY.read_text())
    manifest = json.loads(MANIFEST.read_text())
    firmware = (ROOT / manifest["source"]["path"]).read_text()
    state = json.loads(STATE.read_text())
    tasks = state["review_433_roadmap"]["tasks"]
    release = next(task for task in tasks if task["id"] == "R433-17")
    assert release["status"] == "IN_PROGRESS"
    old_default = validate(registry, firmware, False)
    mutated = negative_tests(registry, firmware)
    logger.info("SHELLY_3CT63_RETIRED_GATE=PASS mutated={} "
                "stale_source_default={} release_go=False no_device=1",
                mutated, old_default)


if __name__ == "__main__":
    main()
