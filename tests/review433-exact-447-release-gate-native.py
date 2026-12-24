#!/usr/bin/env python3
"""Reject corrupted .447 evidence without altering production or devices."""

import argparse
from copy import deepcopy
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/review433-exact-447-release-gate.py"


def load_gate():
    """Load production gate helpers without calling its CLI entry point."""
    spec = importlib.util.spec_from_file_location("exact447_gate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(callback, name: str) -> None:
    """Demand a clear failure instead of accepting a forged proof."""
    try:
        callback()
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError(f"Mutation unexpectedly accepted: {name}")


def metadata_cases(gate, record: dict, panel: dict, meter: dict) -> int:
    """Change each safety-critical field in an in-memory fake receipt."""
    variants = {
        "candidate_version": "0.115.448-dev",
        "status": "PASS",
        "native_regression_passed": 0,
        "edge_transition_native_checks": 8,
        "mutation_missing_network_loss": "NOT_DETECTED",
        "ota_attempts": 1,
        "release_go": True,
        "production_modified": True,
        "physical_ct_calibration_accepted": True,
        "lcd_hardware_flicker_accepted": True,
        "physical_sht45_verified": True,
        "historical_qr423_recovered": True,
    }
    for field, value in variants.items():
        bad = deepcopy(record)
        bad[field] = value
        reject(lambda: gate.verify_metadata(bad, panel, meter), field)
    bad_panel = dict(panel, version="0.115.447-dev")
    reject(lambda: gate.verify_metadata(record, bad_panel, meter), "panel")
    bad_meter = dict(meter, device_model="OTHER_MODEL")
    reject(lambda: gate.verify_metadata(record, panel, bad_meter), "meter")
    return len(variants) + 2


def sha_cases(gate, record: dict) -> int:
    """Refuse altered OTA bytes, path substitutions and image-size edits."""
    bad = deepcopy(record)
    bad["images"]["ota.bin"]["sha256"] = "0" * 64
    reject(lambda: gate.verify_files(ROOT, bad), "ota_hash")
    bad = deepcopy(record)
    bad["images"]["factory.bin"]["path"] = "/tmp/forged-image.bin"
    reject(lambda: gate.verify_files(ROOT, bad), "factory_path")
    bad = deepcopy(record)
    bad["images"]["elf"]["bytes"] += 1
    reject(lambda: gate.verify_files(ROOT, bad), "elf_bytes")
    return 3


def stale_receipt_cases(gate, record, state, history, old) -> int:
    """Never let an old candidate or historical graph authorize .447."""
    bad_old = deepcopy(old)
    bad_old["software"]["source_sha256"] = record["source_sha256"]
    reject(lambda: gate.blocker_list(history, state, bad_old, record),
           "old_source_receipt")
    bad_old = deepcopy(old)
    bad_old["software"]["candidate_ota_sha256"] = (
        record["images"]["ota.bin"]["sha256"])
    reject(lambda: gate.blocker_list(history, state, bad_old, record),
           "old_image_receipt")
    bad_history = dict(history, release_go=True)
    reject(lambda: gate.blocker_list(bad_history, state, old, record),
           "historic_release")
    return 3


def file_safety_cases(gate) -> int:
    """Refuse linked, malformed, and non-finite JSON evidence files."""
    with TemporaryDirectory(prefix="usp447-evidence-") as directory:
        folder = Path(directory)
        valid = folder / "valid.json"
        valid.write_text('{"status": "NO_GO"}')
        assert gate.read_json(valid)["status"] == "NO_GO"
        linked = folder / "linked.json"
        linked.symlink_to(valid)
        reject(lambda: gate.read_json(linked), "symlink")
        invalid = folder / "invalid.json"
        invalid.write_text('{"value": NaN}')
        reject(lambda: gate.read_json(invalid), "nan")
        invalid.write_text('[]')
        reject(lambda: gate.read_json(invalid), "non_object")
    return 3


def main() -> None:
    """Re-test the actual evidence and corrupted proof variants."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = load_gate()
    record = gate.read_json(gate.BASE / "software-evidence.json")
    panel = gate.read_json(gate.BASE / "panel-installed-version-readonly.json")
    meter = gate.read_json(gate.BASE / "shelly-3ct63-post447-readonly.json")
    old = gate.read_json(
        ROOT / "artifacts/review433-r15-sht45-physical-20261119/release-gate.json")
    state = gate.read_json(gate.STATE / "firmware-progress.json")
    history = gate.read_json(
        gate.HISTORIC / "qr423-historical-audit.json")
    gate.verify_metadata(record, panel, meter)
    assert gate.verify_files(ROOT, record)
    assert gate.collect()["release_go"] is False
    count = metadata_cases(gate, record, panel, meter)
    count += sha_cases(gate, record)
    count += stale_receipt_cases(gate, record, state, history, old)
    count += file_safety_cases(gate)
    logger.info("REVIEW433_EXACT447_GATE_NATIVE=PASS cases={} "
                "valid_no_go=1 mutation_rejected={} ota=0", count + 1, count)


if __name__ == "__main__":
    main()
