#!/usr/bin/env python3
"""Read-only admission of the pinned ESPHome .478 recovery plan."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from loguru import logger

import entrypoint_recovery_io as io
from entrypoint_recovery_state import Change, PHASES, Recovery, require

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "artifacts/engineering-codegen478-recovery-plan-20261126-125943"
PIN = "493d58cb51b6178e7aa5d2328c009981d5a8c7df31ba5f728dddd2fd23f5c4cc"
TARGET = Path("/opt/esphome-2026.11.1")


def blob(path: Path, expected: str) -> bytes:
    """Verify exact bounded payload bytes against the pinned digest."""
    io.validate_path(path)
    observed = io.observe(path)
    if observed is None or hashlib.sha256(observed[0]).hexdigest() != expected:
        raise ValueError("Recovery payload identity mismatch")
    return observed[0]


def load_plan() -> tuple[Change, ...]:
    """Translate the exact reviewed plan into bounded candidate transitions."""
    plan = json.loads(blob(PLAN / "plan.json", PIN))
    require(plan["target"] == str(TARGET))
    require(len(plan["entries"]) == 45 and len(plan["records"]) == 24)
    rows = []
    for item in plan["entries"]:
        relative = Path("bin") / item["name"]
        require(TARGET / relative == Path(item["target"]))
        data = blob(PLAN / relative, item["sha256"])
        require(len(data) == item["bytes"])
        rows.append(Change(relative, None, (data, item["mode"])))
    for item in plan["records"]:
        relative = Path(item["path"]).relative_to(TARGET)
        require(relative.name == "RECORD")
        before = blob(PLAN / item["before"], item["before_sha256"])
        after = blob(PLAN / item["after"], item["after_sha256"])
        rows.append(Change(relative, (before, item["mode"]),
                           (after, item["mode"])))
    return tuple(rows)


def verify_preflight(root: Path, rows: tuple[Change, ...]) -> str:
    """Observe initial target and marker identities without writing anything."""
    transaction = Recovery(root, rows)
    for phase in (*PHASES, "LOCK"):
        path = root / phase
        require(io.observe(path) is None)
        require(io.observe(io.staged_path(path)) is None)
    transaction.verify(False)
    return transaction.pin


def main() -> int:
    """Expose only read-only admission; no apply or rollback CLI exists."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true",
                        help="Verify exact plan and initial state (default)")
    parser.parse_args()
    try:
        rows = load_plan()
        pin = verify_preflight(TARGET, rows)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        logger.error("ENTRYPOINT_ADMISSION=BLOCKED")
        return 2
    print(json.dumps({"schema": "usp-entrypoint-admission-v1",
                      "status": "READ_ONLY_PASS", "plan_sha256": PIN,
                      "state_plan_sha256": pin, "targets": len(rows),
                      "application": "NOT_AUTHORIZED_BY_PREFLIGHT"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
