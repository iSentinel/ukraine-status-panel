#!/usr/bin/env python3
"""Read-only admission for the fixed private .478 generation plan."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
from hashlib import file_digest, sha256
from pathlib import Path
from typing import Any

from loguru import logger

import entrypoint_recovery_io as io
from codegen478_runner import Attempt, locked, private_directory, require

ROOT = Path(__file__).resolve().parents[1]
PLAN_DIR = ROOT / "artifacts/engineering-codegen478-private-admission-20261126-200001"
PIN = "19927ed7ea88d732b1a684d39345b543dbb3e5eee42728cc9b1fb3ed017c4c95"
LOCK = ROOT / ".work-state/production-build.lock"
INV = ROOT / ("artifacts/engineering-codegen478-inputs-20261126-091338/"
              "input-inventory.private.json")
FLOOR = 6710886400


def identity(path: Path) -> dict[str, Any]:
    """Hash a bounded canonical regular file and reject observed changes."""
    require(path.resolve() == path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode)
                and before.st_size <= 128 * 1024**2)
        digest = file_digest(stream, "sha256").hexdigest()
        after = os.fstat(stream.fileno())
    require((before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            == (after.st_size, after.st_mtime_ns, after.st_ctime_ns))
    return {"bytes": before.st_size, "sha256": digest}


def load_plan() -> dict[str, Any]:
    """Load only the pinned private plan, never arbitrary paths."""
    private_directory(PLAN_DIR)
    observed = io.observe(PLAN_DIR / "plan.json")
    require(observed is not None and observed[1] == 0o600)
    require(identity(PLAN_DIR / "plan.json")["sha256"] == PIN)
    require(sha256(observed[0]).hexdigest() == PIN)
    plan = json.loads(observed[0])
    require(plan["schema"] == "usp-478-private-generation-plan-v1")
    return plan


def inputs(plan: dict[str, Any]) -> int:
    """Revalidate known input bytes and alias destinations."""
    for rel, expected in plan["pinned_inputs"].items():
        require(identity(ROOT / rel) == expected)
    observed = io.observe(INV)
    require(observed is not None)
    require(sha256(observed[0]).hexdigest()
            == plan["pinned_inputs"][str(INV.relative_to(ROOT))]["sha256"])
    inv = json.loads(observed[0])
    count = 0
    for base, rows in inv["roots"].items():
        for rel, expected in rows.items():
            require(identity(ROOT / base / rel) == expected)
            count += 1
    require(count == plan["input_files_rechecked"] == 6719)
    for rel, target in inv["aliases"].items():
        require(str((ROOT / rel).resolve()) == target)
    return count


def empty_paths(plan: dict[str, Any]) -> None:
    """Reject all existing generation paths and unexpected private files."""
    data = PLAN_DIR / "data"
    private_directory(data)
    font = data / "font"
    private_directory(font)
    require(set(data.iterdir()) == {font})
    observed = io.observe(INV)
    require(observed is not None)
    require(sha256(observed[0]).hexdigest()
            == plan["pinned_inputs"][str(INV.relative_to(ROOT))]["sha256"])
    rows = json.loads(observed[0])["roots"]["firmware/.esphome/font"]
    require({p.name for p in font.iterdir()} == set(rows))
    for rel, expected in rows.items():
        require(identity(font / rel) == expected)
    for key in ("build", "sidecar", "compiled_config"):
        path = Path(plan["paths"][key])
        require(path.is_relative_to(data) and path.resolve() == path
                and not path.exists() and not path.is_symlink())
    for prefix in ("firmware/.esphome/.esphome/build",
                   "firmware/.esphome/build"):
        path = ROOT / prefix / "usp-esphome-migration-preview-0-115-478"
        require(path.resolve() == path and not path.exists())


def check_idle() -> None:
    """Check observed project jobs, compiler processes, and disk floor."""
    observed = io.observe(ROOT / ".work-state/firmware-progress.json")
    require(observed is not None)
    require(json.loads(observed[0]).get("active_jobs") == [])
    names = subprocess.check_output(["ps", "-eo", "comm"], timeout=10)
    blocked = {"ninja", "cmake", "cc1", "cc1plus", "ccache", "make"}
    require(not any(n in blocked or n.startswith("xtensa-")
                    for n in names.decode().splitlines()))
    require(shutil.disk_usage(ROOT).free >= FLOOR)


def check_only() -> int:
    """Run the original gate and revalidate the private plan under lock."""
    gate = subprocess.run(
        ["bash", str(ROOT / "scripts/codegen478-safe.sh"), "--check-only"],
        cwd=ROOT, capture_output=True, timeout=45,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    require(gate.returncode == 0 and b"generation=BLOCKED" in gate.stdout)
    with locked(LOCK):
        plan = load_plan()
        check_idle()
        require(Attempt(PLAN_DIR, LOCK, PIN).status() == "READY")
        count = inputs(plan)
        empty_paths(plan)
        check_idle()
    return count


def main() -> int:
    """Expose only read-only admission; real generation remains blocked."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-only", action="store_true")
    modes.add_argument("--inspect", action="store_true")
    args = parser.parse_args()
    try:
        if args.inspect:
            load_plan()
            status = Attempt(PLAN_DIR, LOCK, PIN).inspect()
            count = 0
        else:
            count = check_only()
            status = "PREFLIGHT_PASS"
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        logger.error("CODEGEN478=BLOCKED_OR_UNCERTAIN")
        return 2
    print(json.dumps({"schema": "usp-478-runner-admission-v1",
                      "status": status, "input_files": count,
                      "plan_sha256": PIN, "generation": "BLOCKED"}))
    return 0 if status in ("READY", "PREFLIGHT_PASS") else 2


if __name__ == "__main__":
    raise SystemExit(main())
