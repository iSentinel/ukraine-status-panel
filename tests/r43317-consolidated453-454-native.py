#!/usr/bin/env python3
"""Reject cross-release approval, physical proof and source-only OTA forgery."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/review433-consolidated453-454-gate.py"
RECEIPT = ROOT / ("artifacts/review433-consolidated453-454-20261119-1849/"
                  "r43317-cross-release-gate.json")


def verifier():
    """Load offline read-only gate without launching its CLI."""
    spec = importlib.util.spec_from_file_location("release453_454_gate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def refuse(gate, records: dict, pins: dict) -> int:
    """Require a fabricated release success or source to fail closed."""
    try:
        gate.gather(records, pins)
    except (ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Forged cross-release evidence passed")


def mutate(gate, original: dict, pins: dict) -> int:
    """Reject ten false release, version and source conditions."""
    changes = (
        ("panel", "version", "0.115.453-dev"),
        ("sht45", "version", "0.115.453-dev"),
        ("owner", "exact_hashes_explicitly_confirmed_by_owner", True),
        ("owner", "formal_release_approval_record_created", True),
        ("ota454", "source_454_full_xtensa_build", True),
        ("ota454", "source_454_approved_by_owner", True),
        ("ota454", "derived_config_sha256", "0" * 64),
        ("settings", "physical_touch_accepted", True),
        ("home", "physical_visual_accepted", True),
        ("frame", "full_r43305_acceptance", True),
        ("exact453", "release_go", True),
        ("ota454", "diagnostic_preview_actions", 0),
    )
    count = 0
    for record, field, value in changes:
        fake = deepcopy(original)
        fake[record][field] = value
        count += refuse(gate, fake, pins)
    fake = deepcopy(original)
    fake["exact453"]["release_blockers"] = fake["exact453"]["release_blockers"][:-1]
    count += refuse(gate, fake, pins)
    fake = deepcopy(original)
    fake["frozen453"]["images"]["ota.bin"]["sha256"] = "0" * 64
    count += refuse(gate, fake, pins)
    return count


def main() -> None:
    """Bind saved verdict and mutations to same exact original artifacts."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = verifier()
    records, pins = gate.evidence()
    result = gate.gather(records, pins)
    saved = json.loads(RECEIPT.read_text())
    for name in ("status", "open_exact453_blockers", "receipt_sha256",
                 "release_go", "production_454_elf_or_ota_built"):
        if result[name] != saved[name]:
            raise ValueError("Saved consolidated release evidence drifted")
    if len(result["open_exact453_blockers"]) != 8:
        raise ValueError("Unwaived release gates missing")
    count = mutate(gate, records, pins)
    if count != 14:
        raise ValueError("Unsafe mutation was not rejected")
    logger.info("R43317_CONSOLIDATED_NATIVE=PASS"
                " mutations={} candidate453=NO_GO candidate454=UNBUILT"
                " ota=0", count)


if __name__ == "__main__":
    main()
