#!/usr/bin/env python3
"""Verify .457 selected-region bindings and actual .452 Neptun watch model."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ("firmware/ukraine-status-panel-power-style-"
                 "pilot-preview-0.115.457-dev.yaml")
MAIN = ROOT / ("firmware/.esphome/.esphome/build/"
               "usp-power-style-pilot-preview-0-115-457/src/main.cpp")
HEADER = ROOT / "include/usp_fullscreen_region_watch_452.h"
NATIVE = ROOT / "tests/fullscreen-region-watch-native.py"
CASE = ROOT / "tests/fullscreen-region-watch-native.cpp"
PINS = {
    CONFIG: "b3623a2f555d235003787edad2e655167ee13789211e796d9efaccee9a8d7d10",
    MAIN: "dcbf0b8631fe0fbed132807f82d535771e100c2daa9a57c93d3cf4ee7731d0df",
    HEADER: "41452a51446890d476126736a26b01830e1f449d1bda9227479d2d013a458099",
}


def original():
    """Load exact map/source contract without defaulting to old .433 YAML."""
    spec = importlib.util.spec_from_file_location("region457_contract", NATIVE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pin() -> None:
    """Reject stale generated tree or any altered .457 region-watcher input."""
    for path, expected in PINS.items():
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Region-watch exact source drift: " + str(path))
    generated = MAIN.parent / HEADER.name
    if generated.read_bytes() != HEADER.read_bytes():
        raise ValueError("Region watch source header not present in .457")
    if MAIN.read_text().count('#include "usp_fullscreen_region_watch_452.h"') != 1:
        raise ValueError("Generated target did not include verified tracker")


def check_kyiv_anchor(text: str) -> None:
    """Require both fullscreen and selection paths to retain Kyiv coordinates."""
    key = "id(alert_region_ua_32_mask), 259, 95"
    if text.count(key) != 2:
        raise ValueError("One of the Kyiv city anchor coordinates changed")


def baseline() -> None:
    """Repeat original 25-region transition and duplicate ID matrix."""
    run = subprocess.run(
        [sys.executable, str(ROOT / "tests/r43318-region-watch452-native.py")],
        cwd=ROOT, capture_output=True, text=True, timeout=90)
    if run.returncode or "R43318_WATCH452=PASS" not in (run.stdout + run.stderr):
        raise ValueError("Previously validated 25-region tracker regressed")


def current(qa, folder: Path) -> None:
    """Exercise the real .452 header with the exact new .457 source layout."""
    cpp = CASE.read_text()
    include = '#include "usp_fullscreen_region_watch.h"'
    if cpp.count(include) != 1:
        raise ValueError("Native scenario fixture header changed")
    fixture = folder / "watch457-native.cpp"
    fixture.write_text(cpp.replace(
        include, '#include "usp_fullscreen_region_watch_452.h"'))
    qa.verify_map_bindings(CONFIG)
    check_kyiv_anchor(CONFIG.read_text())
    qa.run_native(HEADER, fixture)


def mutations(qa, folder: Path) -> int:
    """Reject four ways to misbind a map mask or threat marker to selection."""
    old = CONFIG.read_text()
    changes = (
        ("id(alert_region_ua_32_mask), 259, 95",
         "id(alert_region_ua_32_mask), 259, 96", 2),
        ("snapshot.sequence, selected, fresh, locate",
         "snapshot.sequence, 0, fresh, locate", 1),
        ("id(schedule_fullscreen_threat_icons_refresh).execute()",
         "/* threat icons refresh removed */", 1),
        ("slot.border = locate(point) == selected ? usp_ui_design_tokens::WATCH_BORDER : slot.semantic;",
         "slot.border = slot.semantic;", 1),
    )
    rejected = 0
    for index, (before, after, number) in enumerate(changes):
        if old.count(before) != number:
            raise ValueError("Selected map mutation anchor changed")
        path = folder / f"bad-map-{index}.yaml"
        path.write_text(old.replace(before, after, 1))
        try:
            qa.verify_map_bindings(path)
            check_kyiv_anchor(path.read_text())
        except (RuntimeError, ValueError):
            rejected += 1
    return rejected


def main() -> None:
    """Keep physical hitbox and visual acceptance open despite source QA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    pin()
    qa = original()
    baseline()
    with TemporaryDirectory(prefix="region-watch457-") as name:
        folder = Path(name)
        current(qa, folder)
        if mutations(qa, folder) != 4:
            raise ValueError("Region map identity mutation accepted")
    logger.info("R43318_WATCH457=SOURCE_HOST_PASS "
                "regions=25 kyiv_city=1 baseline_cases=6425 "
                "negative_mutations=4 physical_touch=NO_GO ota=0")


if __name__ == "__main__":
    main()
