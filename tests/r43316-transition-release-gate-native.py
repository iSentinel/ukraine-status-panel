#!/usr/bin/env python3
"""Keep optional transitions disabled until hardware LCD acceptance passes."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "tests/future/r43316"
SOURCE = ROOT / ("firmware/ukraine-status-panel-outage-redraw-"
                 "r2-source-0.115.433-dev.yaml")
STATE = ROOT / ".work-state/firmware-progress.json"
READINESS = ROOT / ("artifacts/review433-dma-investigation-20261118/"
                    "441-coverage-revalidated/readiness-441.json")


def reconcile(stage: str, evidence: dict) -> bool:
    """Do not promote a completed stage backed by physical NO_GO evidence."""
    ready = stage == "COMPLETED"
    if ready and (evidence.get("status") != "EVIDENCE_READY_MANUAL_REVIEW"
                  or evidence.get("missing")):
        raise RuntimeError("DMA stage claims completion without evidence")
    return ready


def hardware_gate() -> bool:
    """Require a consistent physical evidence status before using effects."""
    state = json.loads(STATE.read_text()) if STATE.is_file() else {}
    tasks = {x["id"]: x for x in state.get(
        "review_433_roadmap", {}).get("tasks", [])}
    evidence = (json.loads(READINESS.read_text())
                if READINESS.is_file() else
                {"status": "NO_GO", "missing": ["no_physical_evidence"]})
    phase = tasks.get("R433-08", {}).get("status", "UNVERIFIED")
    ready = reconcile(phase, evidence)
    if not ready and "usp_transition_policy.h" in SOURCE.read_text():
        raise RuntimeError("Transition code enabled before LCD acceptance")
    return ready


def run_one(name: str) -> str:
    """Compile the actual C++ policy and route fixtures with sanitizers."""
    source = PILOT / name
    with TemporaryDirectory(prefix="usp-r43316-") as folder:
        executable = Path(folder) / "check"
        args = [
            "g++", "-std=c++17", "-O1", "-Wall", "-Wextra",
            "-Werror", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", "-fno-pie", "-no-pie",
            "-I", str(PILOT), "-I", str(ROOT / "include"),
            str(source), "-o", str(executable),
        ]
        subprocess.run(args, capture_output=True, check=True, timeout=65)
        result = subprocess.run(
            [str(executable)], capture_output=True, text=True,
            check=False, timeout=25,
        )
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        if "R43316_TRANSITION" not in result.stdout:
            raise RuntimeError("Expected native PASS evidence unavailable")
        return result.stdout.strip()


def main() -> None:
    """Run source-only checks; never change UI/NVS/OTA or hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    accepted = hardware_gate()
    proof = (json.loads(READINESS.read_text())
             if READINESS.is_file() else {"status": "NO_GO"})
    if proof["status"] == "NO_GO":
        try:
            reconcile("COMPLETED", proof)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Premature hardware approval was accepted")
    for name in ("transition-policy-native.cpp",
                 "transition-nav-native.cpp"):
        logger.info("{}", run_one(name))
    logger.info("R43316_TRANSITION_RELEASE_GUARD=PASS "
                "hardware_ready={} production_animated=False",
                accepted)


if __name__ == "__main__":
    main()
