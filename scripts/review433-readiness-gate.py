#!/usr/bin/env python3
"""Produce a fail-closed, source-only readiness summary for Review 433."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger

from review433_readiness459 import collect_459
from review433_readiness461 import collect_461
from review433_readiness463 import collect_463

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / "artifacts/review433-r17-software-smoke-20261118"
BUILD = ROOT / ("artifacts/review433-weather-room-preview-20261118/"
                "r2/r43315-exact-443-build-proof.json")
HIST = ROOT / ("artifacts/build-cache-clean-20261118/"
               "qr423-historical-audit.json")
STATE = ROOT / ".work-state/firmware-progress.json"
MANIFEST = ROOT / ".work-state/active-firmware-release.json"
IDENTITY = QA / "panel-identity-readonly.json"


def read_json(path: Path) -> dict:
    """Read one existing, ordinary JSON evidence file."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Required evidence unavailable: {path}")
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"Expected evidence object: {path}")
    return value


def sha(path: Path) -> str:
    """Compute a SHA256 pin of an existing input."""
    return sha256(path.read_bytes()).hexdigest()


def software_gate(build: dict, smoke: dict, release: dict) -> dict:
    """Accept compilation and smoke independently of the full QA gate."""
    expected = release["source"]["sha256"]
    if build["source_sha256"] != expected or smoke["source_sha256"] != expected:
        raise ValueError("Source evidence does not match release pin")
    if smoke["passed"] != 16 or smoke["failed"] or smoke["total"] != 16:
        raise ValueError("Source smoke evidence incomplete")
    if build["status"] != "PASS_EXACT_SOURCE_ISOLATED_BUILD":
        raise ValueError("Exact-source build has not passed")
    if build["release_go"] or build["ota_attempts"]:
        raise ValueError("Unexpected release or OTA mutation")
    return {"compilation": "PASS", "smoke_16": "PASS",
            "source_sha256": expected,
            "candidate_ota_sha256": build["images"]["ota.bin"]["sha256"]}


def block_reasons(state: dict, historical: dict) -> list:
    """Report missing gates instead of silently skipping them."""
    tasks = {item["id"]: item for item in
             state["review_433_roadmap"]["tasks"]}
    reasons = []
    if historical["status"] != "HISTORIC_QR423_GRAPH_NOT_REPRODUCED":
        raise ValueError("Historical QA status requires manual review")
    if any(item["status"] == "FAIL" for item in historical["tests"].values()):
        reasons.append("ORIGINAL_QR423_NINJA_DEPENDENCY_EVIDENCE_MISSING")
    if tasks["R433-08"]["status"] != "COMPLETED":
        reasons.append("R43308_DMA_FLICKER_PHYSICAL_ACCEPTANCE_OPEN")
    if tasks["R433-15"]["status"] != "COMPLETED":
        reasons.append("R43315_WEATHER_ROOM_FULL_AND_HARDWARE_ACCEPTANCE_OPEN")
    if tasks["R433-16"]["status"] != "COMPLETED":
        reasons.append("R43316_TRANSITION_HARDWARE_GATE_OPEN")
    return reasons


def collect() -> dict:
    """Preserve all source, panel and production identities."""
    build = read_json(BUILD)
    smoke = read_json(QA / "r43317-smoke.json")
    history = read_json(HIST)
    state = read_json(STATE)
    manifest = read_json(MANIFEST)
    identity = read_json(IDENTITY)
    source = ROOT / manifest["source"]["path"]
    production = ROOT / manifest["production"]["path"]
    if sha(source) != manifest["source"]["sha256"]:
        raise ValueError("Source changed after manifest pin")
    if sha(production) != manifest["production"]["sha256"]:
        raise ValueError("Production changed after manifest pin")
    checks = software_gate(build, smoke, manifest)
    blockers = block_reasons(state, history)
    if not blockers:
        blockers.append("OWNER_RELEASE_APPROVAL_NOT_GRANTED")
    return {"stage": "R433-17",
            "timestamp": datetime.now().astimezone().isoformat(),
            "status": "SOFTWARE_PARTIAL_PASS_RELEASE_NO_GO",
            "software": checks, "blockers": blockers,
            "production_sha256": sha(production),
            "panel_version_readonly": identity["version"],
            "panel_build_readonly": identity["build"],
            "ota_attempts": 0, "release_go": False,
            "device_modified": False}


def main() -> None:
    """Write evidence exclusively and show release decision."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--candidate", choices=("0.115.443-dev", "0.115.459-dev",
                              "0.115.461-dev", "0.115.463-dev"),
        default="0.115.443-dev", help="Select evidence for an exact candidate",
    )
    args = parser.parse_args()
    if args.candidate == "0.115.463-dev":
        result = collect_463()
    elif args.candidate == "0.115.461-dev":
        result = collect_461()
    elif args.candidate == "0.115.459-dev":
        result = collect_459()
    else:
        result = collect()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    if args.candidate == "0.115.463-dev":
        qa = result["software"]["source"]
        summary = f'{qa["passed"]}/{qa["total"]}'
    elif args.candidate == "0.115.461-dev":
        qa = result["software"]["expanded"]
        summary = f'{qa["passed"]}/{qa["total"]}'
    elif args.candidate == "0.115.459-dev":
        qa = result["software"]["one_pass"]
        summary = f'{qa["passed"]}/{qa["total"]}'
    else:
        summary = result["software"]["smoke_16"]
    logger.info(
        "R43317_READINESS={} candidate={} software={} blockers={} ota=0",
        result["status"], args.candidate, summary, len(result["blockers"]),
    )
    for blocker in result["blockers"]:
        logger.info("RELEASE_BLOCKER {}", blocker)


if __name__ == "__main__":
    main()
