#!/usr/bin/env python3
"""Fail-closed read-only .471 preview acceptance and formal release matrix."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PIN = "818ab166abb5fa47020f616a14e30db0afe3154dd5e012741d6535ad35285422"
BASE = Path("artifacts/ai-quota466-20261123")
CANDIDATE = BASE / "hidden471-chat-072134"
LIVE = BASE / "hidden471-readonly-115132"
LEDGER = BASE / "hidden471-map-final-110115"


def sha(path):
    """Read a file checksum without opening secret-bearing material."""
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def read(name):
    """Read JSON from a known project-relative file."""
    return json.loads((ROOT / name).read_text())


def pinned_candidate():
    """Require the original .471 candidate source SHA256 to match."""
    record = (ROOT / CANDIDATE / "candidate.sha256").read_text().strip()
    digest, file_name = record.split("  ", 1)
    file = ROOT / file_name
    return file.exists() and sha(file) == digest


def collect():
    """Assemble read-only hashes and acceptance observations."""
    ota = read(CANDIDATE / "supervised-ota/receipt.json")
    owner = read(CANDIDATE / "owner-acceptance/owner-visual.json")
    identity = read(LIVE / "identity.json")
    health = read(LIVE / "summary.json")
    sensor = read(LIVE / "optional-sensors.json")
    ledger = read(LEDGER / "coverage.json")
    board = read(CANDIDATE / "board.json")
    policy = read(Path(".work-state/release-approval-policy.json"))
    state = read(Path(".work-state/firmware-progress.json"))
    image = ROOT / CANDIDATE / "frozen-471/firmware.ota.bin"
    return {
        "actual_image_sha": sha(image), "source_pinned": pinned_candidate(),
        "board_status": board.get("status"),
        "ota": ota, "owner": owner, "identity": identity,
        "health": health, "sht4x": sensor,
        "historical_counts": ledger.get("counts"),
        "release_policy": policy,
        "live_state_version": state.get("physical_device_version_actual"),
        "formal_optical": False, "formal_gt911_uart": False,
        "qr423_build_epoch_sealed": False, "sht4x_hardware_pass": False,
        "shelly_ct_calibration_attested": False,
        "formal_release_owner_approval": False,
    }


def core_checks(data):
    """Verify current-image safety evidence without authorizing release."""
    ota, owner = data["ota"], data["owner"]
    health = data["health"]
    return {
        "image_sha256": data["actual_image_sha"] == PIN,
        "candidate_source_pin": data["source_pinned"],
        "board_contract": data["board_status"] == "PASS",
        "single_encrypted_ota": ota.get("image_sha256") == PIN
        and ota.get("ota_attempts") == 1 and ota.get("encrypted_transport"),
        "live_version": data["identity"].get("version") == "0.115.471-dev"
        and data["live_state_version"] == "0.115.471-dev",
        "owner_six_checks": owner.get("manual_acceptance") == "PASS_6_OF_6"
        and all(value == "PASS" for value in owner.get("checks", {}).values())
        and len(owner.get("checks", {})) == 6,
        "passive_health": health.get("status") == "PASS_NOT_OPTICAL_ACCEPTANCE"
        and health.get("samples", 0) >= 9
        and not health.get("uptime_reset")
        and health.get("RGB_Late_Frame_Confirmations") == 0
        and health.get("RGB_Hard_Restart_Attempts") == 0
        and health.get("services_invoked") == 0,
        "historic_603_accounted": data["historical_counts"]
        == {"PASS": 599, "FAIL": 4, "TIMEOUT": 0,
            "NOT_RUN_IN_TRACKED_PASSES": 0},
    }


def evaluate(data):
    """Report programmatic checks separately from formal release blockers."""
    checks = core_checks(data)
    blocked = {
        "optical_lcd_trace": not data["formal_optical"],
        "gt911_uart_trace": not data["formal_gt911_uart"],
        "qr423_original_build_provenance": not data["qr423_build_epoch_sealed"],
        "sht4x_physical_acceptance": not data["sht4x_hardware_pass"],
        "shelly_ct_calibration": not data["shelly_ct_calibration_attested"],
        "separate_owner_release_approval": not data["formal_release_owner_approval"],
        "release_policy_version": data["release_policy"].get("supported_release")
        != "0.115.471-dev",
    }
    return {
        "status": "NO_GO_FORMAL_RELEASE",
        "core_preview_checks": checks,
        "core_preview_pass": all(checks.values()),
        "formal_blockers": [name for name, missing in blocked.items() if missing],
        "sht4x_status_observed": data["sht4x"]["states"].get("SHT4x Status"),
        "owner_manual_preview": "PASS_6_OF_6",
        "production_release": "NOT_AUTHORIZED",
        "historical_regression_is_exact_471": False,
        "device_write_actions": 0,
    }


def main():
    """Write one exclusive private assessment; never make release changes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(collect())
    with args.output.open("x") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    logger.info("RELEASE471_MATRIX={} core={} blockers={}",
                result["status"], result["core_preview_pass"],
                len(result["formal_blockers"]))


if __name__ == "__main__":
    main()
