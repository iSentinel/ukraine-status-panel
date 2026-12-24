#!/usr/bin/env python3
"""Check .451 isolated three-phase low-voltage presentation against .450."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEAD = ROOT / "include/usp_pro3em_phase_quality_451.h"
BASE = ROOT / "firmware/ukraine-status-panel-pro3em-warning-lvgl96-preview-0.115.450-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-pro3em-phase-quality-preview-0.115.451-dev.yaml"
CASE = ROOT / "tests/pro3em-phase-quality451-native.cpp"
METER = ROOT / ("artifacts/review433-power-restored-20261119-0850/"
                "pro3em-em-status.private.json")
EVIDENCE = ROOT / ("artifacts/esphome-2026.11.0-lvgl96-preview450-"
                   "20261119/frozen-450/build-evidence.json")


def validate_source() -> None:
    """Require six guarded edits and immutable .450 build input."""
    orig = BASE.read_text()
    modified = NEW.read_text()
    baseline = json.loads(EVIDENCE.read_text())
    if sha256(BASE.read_bytes()).hexdigest() != baseline["config_sha256"]:
        raise ValueError("Previously frozen .450 YAML was modified")
    if '"0.115.451-dev"' not in modified or '"0.115.450-dev"' not in orig:
        raise ValueError("Candidate firmware version not separated")
    if modified.count("usp_pro3em_phase_quality_451::marker(") != 3:
        raise ValueError("Not all L1/L2/L3 secondary flags use voltage QA")
    if modified.count("usp_pro3em_phase_quality_451::outside_normal_voltage(") != 1:
        raise ValueError("Web status is not aggregating voltage warnings")
    if "    - include/usp_pro3em_phase_quality_451.h" not in modified:
        raise ValueError("New header not included by candidate build")
    if "usp_pro3em_phase_quality_451" in orig:
        raise ValueError(".450 release unexpectedly contains .451 helper")
    if modified.count("\nusp_shelly_pro3em_edge:\n") != 1:
        raise ValueError("Candidate must use one active Pro3EM client")


def validate_live_fixture() -> None:
    """Reproduce the real sub-207V L3 with two normal measured phases."""
    snapshot = json.loads(METER.read_text())
    values = [snapshot[phase + "_voltage"] for phase in "abc"]
    if not (values[0] > 207 and values[1] > 207
            and values[2] <= 207 and all(0 < x < 300 for x in values)):
        raise ValueError("Saved lower L3 voltage no longer matches source")
    if any(key.endswith("_flags") for key in snapshot):
        raise ValueError("Original meter unexpectedly supplied warning flags")


def build_run(folder: Path, include_dir: Path) -> subprocess.CompletedProcess:
    """Run the actual .451 helper with UBSan and strict native warnings."""
    compiler = shutil.which("g++") or "g++"
    target = folder / "phase"
    command = [
        compiler, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
        "-fsanitize=undefined", "-fno-sanitize-recover=all",
        "-I", str(include_dir), "-I", str(ROOT / "include"),
        str(CASE), "-o", str(target),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=90)
    return subprocess.run([str(target)], capture_output=True,
                          text=True, timeout=30)


def test_negative(folder: Path) -> int:
    """Reject a deliberately reversed low-voltage branch at runtime."""
    body = HEAD.read_text()
    before = "usp_mains_header::Severity::Normal;"
    after = "usp_mains_header::Severity::Low;"
    if body.count(before) != 1:
        raise ValueError("Native mutation anchor changed")
    path = folder / "mutant"
    path.mkdir()
    (path / HEAD.name).write_text(body.replace(before, after))
    result = build_run(path, path)
    if result.returncode == 0:
        raise ValueError("Unsafe low-voltage mutation passed")
    return 1


def main() -> None:
    """Validate source and regression without writing to the devices."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    before = sha256(HEAD.read_bytes()).hexdigest()
    validate_source()
    validate_live_fixture()
    with TemporaryDirectory(prefix="usp-phase-451-") as temporary:
        folder = Path(temporary)
        good = build_run(folder, ROOT / "include")
        if (good.returncode != 0 or
                "PRO3EM_PHASE_QUALITY451_NATIVE=PASS" not in good.stdout):
            raise ValueError("Native 3phase voltage indicator test failed")
        rejected = test_negative(folder)
    if before != sha256(HEAD.read_bytes()).hexdigest():
        raise ValueError("Physical source modified during QA")
    logger.info("PHASE_QUALITY451=PASS low_l3=202.7V "
                "negative_mutations={} source_only=1 ota=0", rejected)


if __name__ == "__main__":
    main()
