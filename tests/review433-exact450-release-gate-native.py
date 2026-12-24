#!/usr/bin/env python3
"""Reject forged source, image, Owner Approval and QR423 release receipts."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/review433-exact450-release-gate.py"
BASE = ROOT / "artifacts/esphome-2026.11.0-lvgl96-preview450-20261119"


def load():
    """Import the read-only gate without running its CLI."""
    spec = importlib.util.spec_from_file_location("exact450", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rejected(call) -> int:
    """Require a mutated release receipt to fail closed."""
    try:
        call()
    except (ValueError, KeyError, TypeError, AssertionError):
        return 1
    raise AssertionError("Forged release evidence was accepted")


def check_build_mutations(gate, build: dict) -> int:
    """Reject falsified owner approval and older LVGL versions."""
    count = 0
    for key, value in (("owner_approved", True),
                       ("hardware_release_go", True),
                       ("lvgl_version", "9.5.0"),
                       ("candidate", "0.115.443-dev"),
                       ("ota_attempts", 1)):
        fake = deepcopy(build)
        fake[key] = value
        count += rejected(lambda: gate.check_build(fake))
    return count


def check_hash_mutations(gate, build: dict) -> int:
    """Ensure neither image nor source pins can be substituted."""
    image = deepcopy(build)
    image["images"]["ota.bin"]["sha256"] = "0" * 64
    count = rejected(lambda: gate.check_images(image))
    source = deepcopy(build)
    key = next(iter(source["file_pins"]))
    source["file_pins"][key] = "f" * 64
    return count + rejected(lambda: gate.check_sources(source))


def check_other_mutations(gate, qa, panel, sht, lcd, qr) -> int:
    """Reject claimed full host PASS, device promotion and QR423 seal."""
    changed = deepcopy(qa)
    changed["all_runner_pass"] = True
    count = rejected(lambda: gate.check_qa(changed))
    promoted = deepcopy(panel)
    promoted["version"] = "0.115.450-dev"
    count += rejected(lambda: gate.check_physical(
        promoted, sht, lcd, qr))
    patched = deepcopy(qr)
    patched["original_ninja_index_available"] = True
    count += rejected(lambda: gate.check_physical(
        panel, sht, lcd, patched))
    changed_lcd = deepcopy(lcd)
    changed_lcd["hardware_owner_visual_approval"] = True
    count += rejected(lambda: gate.check_physical(
        panel, sht, changed_lcd, qr))
    return count


def main() -> None:
    """Prove exact candidate hashes and fail-closed integrity."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = load()
    report = json.loads((BASE / "exact450-release-gate.json").read_text())
    generated = gate.collect()
    assert generated["status"] == report["status"]
    assert generated["images"] == report["images"]
    assert generated["evidence_sha256"] == report["evidence_sha256"]
    assert report["release_go"] is False and report["ota_attempts"] == 0
    build = gate.read(gate.FROZEN / "build-evidence.json")
    qa = gate.read(BASE / "five-corrected-host-gates.json")
    panel = gate.read(BASE / "panel-after-450-readonly.json")
    sht = gate.read(BASE / "panel-sht-after-450-readonly.json")
    lcd = gate.read(BASE / "r43308-fresh-capture-conclusion.json")
    qr = gate.read(BASE / "qr423-historic-gap-forensics.json")
    rejected_count = check_build_mutations(gate, build)
    rejected_count += check_hash_mutations(gate, build)
    rejected_count += check_other_mutations(gate, qa, panel, sht, lcd, qr)
    assert rejected_count == 11
    logger.info("R43317_EXACT450_NATIVE=PASS pinned={} "
                "negative_mutations={} hardware_release=NO_GO ota=0",
                generated["source_pins_verified"], rejected_count)


if __name__ == "__main__":
    main()
