#!/usr/bin/env python3
"""Reject forged .448 build/physical receipts without contacting devices."""

import argparse
from copy import deepcopy
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/review433-exact-448-release-gate.py"


def load():
    """Load the release checker without running its CLI or device I/O."""
    spec = importlib.util.spec_from_file_location("gate448", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(call, name):
    """A negative safety fixture must be rejected before OTA readiness."""
    try:
        call()
    except (ValueError, TypeError, KeyError):
        return
    raise AssertionError("Corrupt receipt accepted: " + name)


def build_faults(gate, build, previous, history):
    """Reject a false candidate identity, build result or old QA bypass."""
    fields = {
        "candidate_version": "0.115.447-dev",
        "status": "PASS",
        "build_attempts": 0,
        "ota_attempts": 1,
        "release_go": True,
        "physical_device_modified": True,
    }
    for name, value in fields.items():
        bad = dict(build, **{name: value})
        reject(lambda: gate.verify_contract(bad, previous, history), name)
    bad = dict(previous, candidate_version="0.115.446-dev")
    reject(lambda: gate.verify_contract(build, bad, history), "old_version")
    bad = dict(history, release_go=True)
    reject(lambda: gate.verify_contract(build, previous, bad), "historic")
    return len(fields) + 2


def hardware_faults(gate, panel, sht, meter):
    """Reject spoofed panel, connected sensor and calibrated-meter states."""
    altered = dict(panel, version="0.115.448-dev")
    reject(lambda: gate.verify_readbacks(altered, sht, meter), "panel")
    altered = deepcopy(sht)
    altered["values"]["SHT4x Status"] = "CONNECTED"
    reject(lambda: gate.verify_readbacks(panel, altered, meter), "sht")
    altered = dict(meter, model="SPEM-OTHER")
    reject(lambda: gate.verify_readbacks(panel, sht, altered), "meter_model")
    altered = dict(meter, ct_calibration_accepted=True)
    reject(lambda: gate.verify_readbacks(panel, sht, altered), "ct_approval")
    return 4


def source_faults(gate, build):
    """Require exact source SHA256 and frozen OTA byte size."""
    altered = deepcopy(build)
    altered["inputs_sha256"]["candidate_yaml"] = "0" * 64
    reject(lambda: gate.verify_inputs(altered, ROOT), "source_hash")
    altered = deepcopy(build)
    altered["images"]["ota.bin"]["bytes"] += 1
    reject(lambda: gate.verify_inputs(altered, ROOT), "ota_size")
    return 2


def file_faults(gate):
    """Reject links and non-object, non-finite evidence JSON."""
    with TemporaryDirectory(prefix="gate448-") as folder:
        path = Path(folder) / "evidence.json"
        path.write_text('{"ok": true}')
        assert gate.read_object(path)["ok"] is True
        link = Path(folder) / "link.json"
        link.symlink_to(path)
        reject(lambda: gate.read_object(link), "linked_json")
        path.write_text('{"nan": NaN}')
        reject(lambda: gate.read_object(path), "nonfinite_json")
        path.write_text('[]')
        reject(lambda: gate.read_object(path), "non_object")
    return 3


def main() -> None:
    """Confirm valid NO_GO and all malicious evidence fixtures."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = load()
    assert gate.collect()["release_go"] is False
    build = gate.read_object(gate.BASE / "frozen-448/build-evidence.json")
    old = gate.read_object(gate.PREVIOUS / "software-evidence.json")
    history = gate.read_object(gate.HISTORIC / "qr423-historical-audit.json")
    panel = gate.read_object(gate.BASE / "physical-panel-identity-20261119.json")
    sht = gate.read_object(gate.BASE / "physical-panel-sht45-20261119.json")
    meter = gate.read_object(gate.BASE / "physical-shelly-phase-readonly-20261119.json")
    negative = build_faults(gate, build, old, history)
    negative += hardware_faults(gate, panel, sht, meter)
    negative += source_faults(gate, build)
    negative += file_faults(gate)
    logger.info("GATE448_NEGATIVE=PASS rejections={} valid_no_go=1 "
                "hardware_not_bypassed=1 ota=0", negative)


if __name__ == "__main__":
    main()
