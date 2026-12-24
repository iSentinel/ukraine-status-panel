#!/usr/bin/env python3
"""Qualify exact .448 build receipts; always block unaccepted hardware OTA."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/review433-pro3em-warning448-20261119"
PREVIOUS = ROOT / "artifacts/review433-pro3em-edge447-20261119"
HISTORIC = ROOT / "artifacts/build-cache-clean-20261118"


def read_object(path: Path) -> dict:
    """Reject linked, oversized, or malformed JSON receipt objects."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 1048576:
        raise ValueError("Missing or unsafe release evidence")
    value = json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=lambda item: (_ for _ in ()).throw(ValueError(item)),
    )
    if type(value) is not dict:
        raise ValueError("Release evidence is not an object")
    return value


def check_pin(path: Path, expected: str, size=None) -> None:
    """Verify a regular file has the required byte length and SHA256."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing or linked evidence input")
    if (type(expected) is not str or len(expected) != 64
            or any(char not in "0123456789abcdef" for char in expected)):
        raise ValueError("Bad SHA256 pin")
    if size is not None and path.stat().st_size != size:
        raise ValueError("Binary length changed")
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Artifact content does not match its SHA256")


def verify_inputs(evidence: dict, root: Path) -> int:
    """Match all exact .448 configuration, component and build files."""
    paths = {
        "candidate_yaml": "firmware/ukraine-status-panel-pro3em-warning-preview-0.115.448-dev.yaml",
        "health_header": "include/usp_pro3em_health_448.h",
        "previous_447_yaml": "firmware/ukraine-status-panel-pro3em-edge-preview-0.115.447-dev.yaml",
        "shared_pro3em_client": "components/usp_shelly_pro3em_edge/shelly_pro3em_client.cpp",
        "compile_log": "artifacts/review433-pro3em-warning448-20261119/full-build.private.log",
        "compile_commands": "firmware/.esphome/.esphome/build/usp-pro3em-warning-preview-0-115-448/build/compile_commands.json",
    }
    for key, name in paths.items():
        check_pin(root / name, evidence["inputs_sha256"][key])
    if evidence["config_source_hash"] != evidence["inputs_sha256"]["candidate_yaml"]:
        raise ValueError("Unbound candidate configuration")
    if evidence["health_header_sha256"] != evidence["inputs_sha256"]["health_header"]:
        raise ValueError("Unbound warning component")
    for name in ("ota.bin", "factory.bin", "elf"):
        record = evidence["images"][name]
        expected = BASE.relative_to(ROOT) / "frozen-448" / ("firmware." + name)
        if record["frozen_path"] != expected.as_posix():
            raise ValueError("Binary path changed")
        check_pin(root / expected, record["sha256"], record["bytes"])
    return len(paths) + 3


def verify_readbacks(panel: dict, sht: dict, meter: dict) -> None:
    """Require confirmed old panel, missing sensor and uncalibrated CTs."""
    if panel["version"] != "0.115.441-dev":
        raise ValueError("Unexpected physical firmware version")
    if (sht["version"] != panel["version"]
            or sht["values"]["SHT4x Status"] != "NOT DETECTED"
            or sht["qualified"] is not False
            or sht["custom_actions_called"] is not False):
        raise ValueError("SHT45 physical evidence not accepted")
    if (meter["status"] != "THREE_PHASE_RPC_PASS"
            or meter["model"] != "SPEM-003CEBEU63"
            or meter["ct_calibration_accepted"] is not False
            or meter["device_writes"] != 0):
        raise ValueError("Unqualified three-phase meter readback")


def verify_contract(build: dict, previous: dict, history: dict) -> None:
    """Never promote build success to hardware or provenance approval."""
    if (build["candidate_version"] != "0.115.448-dev"
            or build["status"] != "FULL_XTENSA_BUILD_AND_SOURCE_BOUND_PASS_HARDWARE_NO_GO"
            or build["build_attempts"] != 1
            or build["ota_attempts"] != 0 or build["release_go"] is not False
            or build["physical_device_modified"] is not False):
        raise ValueError("Candidate .448 evidence has unsafe status")
    if (previous["candidate_version"] != "0.115.447-dev"
            or previous["source_sha256"] != build["inputs_sha256"]["previous_447_yaml"]):
        raise ValueError("Previous .447 image/source was not preserved")
    if (history["status"] != "HISTORIC_QR423_GRAPH_NOT_REPRODUCED"
            or history["release_go"] is not False):
        raise ValueError("QR423 historical provenance gate changed")


def collect(root: Path = ROOT) -> dict:
    """Assess exact .448 with immutable old and physical readback proofs."""
    base = root / BASE.relative_to(ROOT)
    old = root / PREVIOUS.relative_to(ROOT)
    history = root / HISTORIC.relative_to(ROOT)
    build = read_object(base / "frozen-448/build-evidence.json")
    previous = read_object(old / "software-evidence.json")
    archive = read_object(history / "qr423-historical-audit.json")
    panel = read_object(base / "physical-panel-identity-20261119.json")
    sht = read_object(base / "physical-panel-sht45-20261119.json")
    meter = read_object(base / "physical-shelly-phase-readonly-20261119.json")
    verify_contract(build, previous, archive)
    verify_readbacks(panel, sht, meter)
    checked = verify_inputs(build, root)
    return {
        "stage": "R433-17-EXACT-448",
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "SOFTWARE_EXACT448_ATTESTED_HARDWARE_NO_GO",
        "candidate_version": "0.115.448-dev",
        "physical_version": panel["version"],
        "sha256_files_verified": checked,
        "physical_shelly_rpc": meter["status"],
        "sht45_status": sht["values"]["SHT4x Status"],
        "blockers": build["hardware_blockers"],
        "ota_attempts": 0,
        "device_modified": False,
        "release_go": False,
    }


def main() -> None:
    """Write exclusive software evidence without contacting devices."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = collect()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write("\n")
    logger.info("EXACT448_RELEASE_GATE={} sha_pins={} blockers={} ota=0",
                result["status"], result["sha256_files_verified"],
                len(result["blockers"]))


if __name__ == "__main__":
    main()
