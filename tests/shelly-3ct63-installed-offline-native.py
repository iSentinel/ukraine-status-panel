#!/usr/bin/env python3
"""Validate new 3CT63 offline enrollment without network or panel writes."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "tests/shelly-pro3em-capture-gate.py"
TEMPLATE = ROOT / "docs/SHELLY_3CT63_CAPTURE_BLANK_TEMPLATE.json"
MODEL = "SPEM-003CEBEU63"


def synthetic() -> dict:
    """Construct explicitly simulated tri-phase RPC evidence."""
    return {
        "schema": "usp-shelly-readonly-capture-v1",
        "source": "saved_readonly_rpc",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL, "gen": 2, "profile": "triphase",
        "http_status": 200, "rpc_method": "EM.GetStatus",
        "rpc_status": {
            "id": 0, "a_voltage": 221.1, "b_voltage": 222.2,
            "c_voltage": 223.3, "a_errors": [], "b_errors": [],
            "c_errors": [], "errors": [],
        },
    }


def run_case(folder: Path, name: str, payload: dict, expected: bool) -> None:
    """Invoke existing bounded local JSON gate and verify fail-closed."""
    source = folder / f"{name}-source.json"
    output = folder / f"{name}-gate.json"
    source.write_text(json.dumps(payload, ensure_ascii=False))
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("SHELLY_")}
    command = [sys.executable, str(GATE), "--input", str(source),
               "--expected-model", MODEL, "--output", str(output)]
    result = subprocess.run(
        command, capture_output=True, text=True, env=env,
        check=False, timeout=25,
    )
    report = json.loads(output.read_text())
    assert result.returncode == (0 if expected else 2), name
    assert not report["hardware_accepted"], name
    assert not report["device_contacted"], name
    assert not report["ota_performed"], name
    status = report["status"]
    if expected:
        assert status == "PASS_CAPTURE_SCHEMA_ONLY_HARDWARE_NOT_ACCEPTED"
    else:
        assert status == "NO_GO_CAPTURE_QUALITY"
    logger.info("R433_SHELLY_3CT63_OFFLINE={} {} no_device_contact",
                name, status)


def cases(folder: Path) -> int:
    """Cover model, phases, transport and missing network dependency."""
    blank = json.loads(TEMPLATE.read_text())
    run_case(folder, "blank-before-ip", blank, False)
    good = synthetic()
    run_case(folder, "synthetic-triphase", good, True)
    variants = {
        "missing-phase": ("b_voltage", None),
        "zero-voltage": ("a_voltage", 0),
        "bad-phase-error": ("errors", ["phase_sequence"]),
        "invalid-phase-error": ("c_errors", ["offline"]),
    }
    for label, (key, value) in variants.items():
        sample = synthetic()
        sample["rpc_status"][key] = value
        run_case(folder, label, sample, False)
    mismatched = synthetic()
    mismatched["model"] = "SPEM-003CEBEU"
    run_case(folder, "wrong-model", mismatched, False)
    invalid = synthetic()
    invalid["rpc_method"] = "EM1.GetStatus"
    run_case(folder, "wrong-endpoint", invalid, False)
    return 8


def main() -> None:
    """Run synthetic-only acceptance and keep production untouched."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-3ct63-installed-offline-") as tmp:
        count = cases(Path(tmp))
    logger.info("R433_SHELLY_3CT63_INSTALLED_OFFLINE_NATIVE=PASS "
                "cases={} new_ip_known=False ota=0", count)


if __name__ == "__main__":
    main()
