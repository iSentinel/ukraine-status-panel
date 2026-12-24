#!/usr/bin/env python3
"""Check running-owner audits and checkpoint updates without device access."""

import argparse
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROGRESS = runpy.run_path(str(ROOT / "tests/progress-state-native.py"))
WRITER = runpy.run_path(str(ROOT / "tests/work-checkpoint-native.py"))
STATUSES = ("ACTIVE_CHECK", "IN_PROGRESS", "RUNNING")


def audit_case(status):
    """Reject stale owner fields for every supported running status."""
    with TemporaryDirectory(prefix="usp-owner-audit-") as name:
        root = Path(name)
        state, _frozen = PROGRESS["fixture"](root)
        path = root / ".work-state/OWNER.json"
        owner = dict(
            status=status,
            current_stage=state["current_stage"],
            stage=state["current_stage"],
            note=state["current_task"],
            operation_dir="artifacts/current",
        )
        write = PROGRESS["write_json"]
        module = PROGRESS["MODULE"]
        write(path, owner)
        assert module.audit(root)["status"] == "PASS"
        for key in ("current_stage", "stage", "note"):
            write(path, dict(owner, **{key: "STALE"}))
            assert module.audit(root)["status"] == "FAIL", (status, key)
        directory = root / "artifacts/current"
        directory.mkdir()
        write(path, dict(owner, operation_dir="artifacts/stale"))
        assert module.owner_operation_issues(root, directory), status
    return 5


def writer_case(status):
    """Update the real copied writer while preserving historical ownership."""
    with TemporaryDirectory(prefix="usp-owner-writer-") as name:
        root, script = WRITER["prepare"](name)
        WRITER["write_state"](root)
        path = root / ".work-state/OWNER.json"
        previous = dict(current_stage="HISTORICAL", note="Keep this")
        path.write_text(
            json.dumps(
                dict(
                    status=status,
                    current_stage="STALE",
                    stage="STALE",
                    note="STALE",
                    previous_owner=previous,
                )
            )
        )
        result = WRITER["run"](script, "--from-state")
        assert result.returncode == 0, result.stderr
        owner = json.loads(path.read_text())
        current = WRITER["current_values"](root)
        assert owner["current_stage"] == current["stage"], status
        assert owner["stage"] == current["stage"], status
        assert owner["note"] == current["message"], status
        assert owner["previous_owner"] == previous, status
    return 4


def main():
    """Run independent cases and report all failures without physical I/O."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    failures = []
    checks = 0
    for status in STATUSES:
        for name, action in (("audit", audit_case), ("writer", writer_case)):
            try:
                checks += action(status)
                logger.info("OWNER_STATUS_CASE=PASS {} {}", name, status)
            except AssertionError as error:
                failures.append(
                    dict(case=name, status=status, error=str(error))
                )
                logger.error(
                    "OWNER_STATUS_CASE=FAIL {} {} {}", name, status, error
                )
    logger.info(
        "OWNER_STATUS_NATIVE={} checks={} failures={}",
        "FAIL" if failures else "PASS",
        checks,
        len(failures),
    )
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
