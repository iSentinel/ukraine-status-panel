#!/usr/bin/env python3
"""Verify QR426 offline release gate against real saved evidence."""

import argparse
import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/qr426-offline-release-gate.py"


def gate():
    """Load the actual source-only implementation without running main."""
    spec = spec_from_file_location("qr426_release_gate", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check():
    """Require intact source evidence but all six live release gates blocked."""
    module = gate()
    report = module.assess()
    assert report["status"] == "NO_GO"
    state = json.loads((ROOT / ".work-state/firmware-progress.json").read_text())
    actual = state["physical_device_version_actual"]
    if actual != module.VERSION:
        # A superseded QR426 gate must reject the newer installed device.
        assert report["source_integrity"] == "FAIL_CLOSED"
        assert report["checks"] == {}
        assert report["blockers"] == ["source_evidence_invalid"]
        assert "CHECKPOINT_VERSION_MISMATCH" in report["error"]
        assert report["release_promoted"] is False
        assert report["may_accept_release"] is False
        assert report["device_calls"] == report["ota_attempts"] == 0
        return report
    assert report["source_integrity"] == "PASS"
    assert report["candidate_version"] == module.VERSION
    assert report["release_promoted"] is False
    assert report["may_accept_release"] is False
    assert report["device_calls"] == report["ota_attempts"] == 0
    assert len(report["checks"]) == 6
    assert all(report["checks"].values())
    assert len(report["blockers"]) == 6
    assert "fresh_shelly_power_go_missing" in report["blockers"]
    assert "owner_qr426_map_optical_retest_missing" in report["blockers"]
    assert "twenty_operational_api_external_consumers_unchecked" in report["blockers"]
    assert "exact_production_image_not_signed" in report["blockers"]
    return report


def main():
    """Print a test PASS without accepting any firmware release."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    report = check()
    logger.info("QR426_OFFLINE_RELEASE_GATE_STATIC=PASS checks={} "
                "blockers={} status=NO_GO", len(report["checks"]),
                len(report["blockers"]))


if __name__ == "__main__":
    main()
