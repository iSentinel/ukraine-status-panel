#!/usr/bin/env python3
"""Refuse LCD acceptance from mixed-epoch or missing physical evidence."""

import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/r43308-lcd-evidence-epoch-gate.py"
SAVED = ROOT / ("artifacts/esphome-2026.11.0-lvgl96-preview450-"
                "20261119/r43308-lcd-441-epoch-source-gate-20261119.json")


def module():
    """Read the standalone gate without running the CLI."""
    spec = importlib.util.spec_from_file_location("r43308_epoch", SCRIPT)
    imported = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(imported)
    return imported


def source_evidence(gate) -> dict:
    """Read the three actual old/new records without device contact."""
    return {name: gate.load(path) for name, path in gate.FILES.items()}


def checked(gate, records: dict, expected: str = "0.115.441-dev") -> list:
    """Require fail-closed versions instead of treating a timestamp as proof."""
    report = gate.assess(expected, records)
    if report["release_go"] is not False:
        raise ValueError("LCD epoch gate improperly authorizes a release")
    return report["epoch_gaps"]


def mutation_scenarios(gate, records: dict) -> int:
    """Detect incorrect-version baseline, old analysis and unknown UART."""
    cases = (
        ("baseline", "physical_panel_version", "0.115.450-dev"),
        ("analysis", "version", "0.115.415-dev"),
        ("uart", "firmware_version", None),
    )
    detected = 0
    for name, key, value in cases:
        candidate = deepcopy(records)
        candidate[name][key] = value
        issues = checked(gate, candidate)
        if f"{name}_firmware_epoch_not_verified" in issues:
            detected += 1
    for name in ("frame", "human"):
        candidate = deepcopy(records)
        candidate[name] = None
        if f"{name}_evidence_absent" in checked(gate, candidate):
            detected += 1
    return detected


def main() -> None:
    """Require exactly four real gaps and keep every release flag false."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = module()
    records = source_evidence(gate)
    saved = json.loads(SAVED.read_text())
    expected = gate.assess("0.115.441-dev", records)
    if (saved["status"] != expected["status"]
            or saved["epoch_gaps"] != expected["epoch_gaps"]
            or len(saved["epoch_gaps"]) != 4
            or saved["release_go"] is not False):
        raise ValueError("Saved LCD mixed-epoch evidence was altered")
    for name, path in gate.FILES.items():
        digest = sha256(path.read_bytes()).hexdigest()
        if digest != saved["input_sha256"][name]:
            raise ValueError("Evidence source changed since epoch audit")
    matched = deepcopy(records)
    matched["analysis"]["version"] = "0.115.441-dev"
    matched["uart"]["firmware_version"] = "0.115.441-dev"
    matched["frame"] = {"firmware_version": "0.115.441-dev"}
    matched["human"] = {"observed_firmware_version": "0.115.441-dev"}
    if gate.assess("0.115.441-dev", matched)["release_go"] is not False:
        raise ValueError("Synthetic LCD epoch was accepted as hardware")
    if mutation_scenarios(gate, records) != 5:
        raise ValueError("Outdated LCD evidence was not rejected")
    logger.info("R43308_LCD_EPOCH_GATE=PASS real_gaps=4 "
                "negative_cases=5 synthetic_release=NO_GO ota=0")


if __name__ == "__main__":
    main()
