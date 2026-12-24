#!/usr/bin/env python3
"""Run R433-16 and R433-17 checks once against the frozen .459 snapshot."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from types import SimpleNamespace

from loguru import logger

from review433_readiness459 import collect_459


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / (
    "firmware/ukraine-status-panel-web-repro-preview-0.115.459-dev.yaml"
)
LVGL = ROOT / (
    "firmware/.esphome/.esphome/build/usp-web-repro-preview-0-115-459/"
    "managed_components/lvgl__lvgl"
)
VERSION_PREFIX = "LVGL_VERSION_"
HARDWARE = ROOT / (
    "artifacts/review433-lcd-session-integrity-20261120/readiness441-current.json"
)


def digest(path):
    """Return the fingerprint of the exact bytes used by this check."""
    return sha256(path.read_bytes()).hexdigest()


def run(label, args, directory, timeout=120, expected=0):
    """Save subprocess evidence before reporting a result."""
    log = directory / f"{label}.private.log"
    with log.open("x") as output:
        result = subprocess.run(
            [str(arg) for arg in args], cwd=ROOT, stdout=output,
            stderr=subprocess.STDOUT, check=False, timeout=timeout,
        )
    if result.returncode != expected:
        raise RuntimeError(f"{label} exited {result.returncode}, see {log}")
    return {"exit": result.returncode, "log": str(log),
            "sha256": digest(log)}


def verify_candidate(acceptance):
    """Check explicit direct transitions in the exact candidate source."""
    source = SOURCE.read_text()
    values = re.findall(r"(?m)^\s*animation:\s*(\S+)\s*$", source)
    if not values or any(value != "NONE" for value in values):
        raise ValueError("Frozen candidate contains an animated page route")
    if "usp_transition_policy.h" in source:
        raise ValueError("Host-only transition policy entered candidate")
    if digest(SOURCE) != acceptance["software"]["source_sha256"]:
        raise ValueError("Candidate source differs from acceptance report")
    return len(values)


def run_transition_host(output):
    """Compile a host-only swipe route with the candidate's LVGL sources."""
    gate = runpy.run_path(str(ROOT / "tests/lcd-navigation-lvgl-native.py"))
    args = SimpleNamespace(lvgl_root=LVGL, controller_include=ROOT / "include",
                           sanitize=True)
    cmake = gate["tool_path"]("cmake", None)
    ninja = gate["tool_path"]("ninja", None)
    version = (LVGL / "include/lvgl/lv_version.h").read_text()
    expected = {"MAJOR": 9, "MINOR": 6, "PATCH": 0}
    for name, value in expected.items():
        marker = f"#define {VERSION_PREFIX}{name} {value}"
        if marker not in version.splitlines():
            raise ValueError("Expected LVGL 9.6.0 for the frozen candidate")
    tree = output / "lvgl96-host"
    configure = gate["configure_command"](args, tree, cmake, ninja)
    result = {}
    result["configure"] = run(
        "configure", [*configure, "-DUSP_R43316_TRANSITION_HOST=ON"], output
    )
    result["build"] = run(
        "host-build", [cmake, "--build", tree, "--target",
                       "r43316_transition_host", "-j2"], output, timeout=420
    )
    result["slides"] = run("slides", [tree / "r43316_transition_host"], output)
    log = Path(result["slides"]["log"]).read_text()
    if "R43316_LVGL_HOST_SLIDES=PASS" not in log:
        raise ValueError("Host slides result absent")
    return result


def run_saved_checks(output):
    """Verify frozen software, fail-closed policy and the historical graph."""
    tests = {
        "policy": "r43316-transition-release-gate-native.py",
        "readiness": "review433-readiness459-native.py",
        "frozen": "r43310-frozen459-release-native.py",
    }
    result = {
        name: run(name, [sys.executable, ROOT / "tests" / path], output)
        for name, path in tests.items()
    }
    history = "firmware-423-ninja-header-index-native.py"
    result["qr423"] = run(
        "qr423", [sys.executable, ROOT / "tests" / history], output, expected=1
    )
    log = Path(result["qr423"]["log"]).read_text()
    if "Saved QR423 Ninja dependency graph changed" not in log:
        raise ValueError("Historical failure changed; review its evidence")
    return result


def collect(output):
    """Keep host animation results separate from readiness for a release."""
    before = collect_459()
    routes = verify_candidate(before)
    ledger = json.loads(HARDWARE.read_text())
    if ledger["status"] != "NO_GO" or ledger["physical_flicker_fixed"]:
        raise ValueError("Saved optical evidence needs separate review")
    tests = run_saved_checks(output)
    tests.update(run_transition_host(output))
    after = collect_459()
    for key in ("software", "blockers", "input_sha256"):
        if after[key] != before[key]:
            raise ValueError(f"Frozen evidence changed during checks: {key}")
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "candidate": after["candidate"],
        "panel_version_saved": after["panel_version_readonly"],
        "qa_saved": after["software"]["one_pass"], "checks": tests,
        "candidate_direct_routes": routes, "host_slides_pass": True,
        "r43316_hardware_ready": False, "r43317_release_go": False,
        "release_blockers": after["blockers"],
        "same_session_lcd_missing": ledger["missing"],
        "device_contact": False, "ota_attempts": 0,
    }


def main():
    """Write one new report while leaving build and release state intact."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(exist_ok=False, mode=0o700)
    report = collect(output)
    with (output / "receipt.json").open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    logger.info("R43316 host slides PASS, R43317 release NO_GO for {}",
                report["candidate"])


if __name__ == "__main__":
    main()
