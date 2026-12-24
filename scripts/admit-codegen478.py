#!/usr/bin/env python3
"""Hash-bound private .478 generation admission; never compile or upload."""
from __future__ import annotations

import argparse
import json
import os
import runpy
import shutil
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path
from typing import Any

from loguru import logger

import entrypoint_recovery_io as io
from codegen478_runner import Attempt, locked, private_directory, require
from codegen478_export import verify

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "artifacts/engineering-codegen478-bounded-successor-20261126-204345"
PLAN = DIRECTORY / "plan.json"
PIN = "c4ccd3e5f98829edadc88085b775c24bb165df0378d211d048e83e82e73e82d8"
LOCK = ROOT / ".work-state/production-build.lock"
SELF = ROOT / "scripts/admit-codegen478.py"
QA = "/root/config/.qa-venv/bin/python"
SCOPE = "one-private-only-generate-and-export"
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
       "PYTHONDONTWRITEBYTECODE": "1"}


def read_private(path: Path) -> bytes:
    """Read a canonical owner-only bounded file without following links."""
    require(path.resolve() == path and path.lstat().st_uid == os.geteuid())
    observed = io.observe(path)
    require(observed is not None and observed[1] == 0o600)
    return observed[0]


def approval_value(plan: str, runner: str) -> bytes:
    """Canonical explicit owner decision, not a cryptographic signature."""
    return (json.dumps({"schema": "usp-478-codegen-owner-approval-v1",
                        "decision": "APPROVE", "plan_sha256": plan,
                        "runner_sha256": runner, "scope": SCOPE,
                        "attempt_budget": 1}, sort_keys=True) + "\n").encode()


def check_approval(path: Path, plan: str, runner: str) -> None:
    """Require an existing exact owner approval, never create it here."""
    require(read_private(path) == approval_value(plan, runner))


def load() -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve the fixed review plan and validate its pinned dependencies."""
    private_directory(DIRECTORY)
    raw = read_private(PLAN)
    require(sha256(raw).hexdigest() == PIN)
    plan = json.loads(raw)
    require(plan["schema"] == "usp-478-bounded-successor-review-v1")
    path = ROOT / "scripts/check-codegen478-runner.py"
    require(sha256(read_private(path)).hexdigest() ==
            plan["source_pins"][str(path.relative_to(ROOT))]["sha256"])
    old = runpy.run_path(str(path))
    for group in ("source_pins", "evidence_pins"):
        for rel, expected in plan[group].items():
            require(old["identity"](ROOT / rel) == expected)
    for key in ("parent_plan", "launcher"):
        entry = plan[key]
        require(old["identity"](ROOT / entry["path"]) ==
                {k: entry[k] for k in ("bytes", "sha256")})
    for key, name in (("output", "output"), ("attempt", "attempt"),
                      ("approval", "owner-approval.json")):
        require(Path(plan[key]) == DIRECTORY / name)
    require(plan["attempt_budget"] == 1 and plan["timeout_seconds"] == 180)
    require(plan["quota_bytes"] == 268435456 and plan["quota_inodes"] == 16384)
    require(plan["log_limit_bytes"] == 4194304)
    return plan, old


def absent(path: Path) -> bool:
    """Check absence without accepting a dangling symlink."""
    return not path.exists() and not path.is_symlink()


def checked(command: tuple[str, ...]) -> None:
    """Run a bounded trusted gate, never print raw output."""
    proc = subprocess.run(command, cwd=ROOT, env=ENV,
                          capture_output=True, timeout=45)
    require(proc.returncode == 0)


def old_gate() -> None:
    """Retain original check-only path and its blocked generation status."""
    proc = subprocess.run(("/bin/bash", str(ROOT / "scripts/codegen478-safe.sh"),
                           "--check-only"), cwd=ROOT, env=ENV,
                          capture_output=True, timeout=45)
    require(proc.returncode == 0 and b"generation=BLOCKED" in proc.stdout)


def locked_inputs(plan: dict[str, Any], old: dict[str, Any],
                  reserve: bool = True) -> int:
    """Revalidate input identities and frozen board pins under the lock."""
    old["check_idle"]()
    original = old["load_plan"]()
    count = old["inputs"](original)
    old["empty_paths"](original)
    require(Attempt(old["PLAN_DIR"], LOCK, old["PIN"]).status() == "READY")
    parent = ROOT / "artifacts/ai-quota466-20261123/preview477-b0-full-20261125-080628"
    for filename in ("admission.sha256", "frozen.sha256"):
        checked(("/usr/bin/sha256sum", "--check", "--strict",
                 str(parent / filename)))
    for cfg in ("ukraine-status-panel-lvgl-histogram-preview-0.115.477-dev.yaml",
                "ukraine-status-panel-esphome-migration-preview-0.115.478-dev.yaml"):
        checked((QA, str(ROOT / "scripts/mcu-board-contract.py"),
                 "--config", str(ROOT / "firmware" / cfg)))
    budget = plan["export_reservation_bytes"] if reserve else 0
    require(shutil.disk_usage(ROOT).free >= plan["disk_floor"] + budget)
    old["check_idle"]()
    return count


def fresh(plan: dict[str, Any]) -> None:
    """Reject a previous attempt or any partially prepared output."""
    require(all(absent(Path(plan[key])) for key in ("output", "attempt")))


def check_only() -> dict[str, Any]:
    """Observe eligibility without creating directories or approval."""
    old_gate()
    with locked(LOCK):
        plan, old = load()
        fresh(plan)
        count = locked_inputs(plan, old)
        runner = sha256(read_private(SELF)).hexdigest()
        approved = not absent(Path(plan["approval"]))
        if approved:
            check_approval(Path(plan["approval"]), PIN, runner)
    return {"status": "READY_FOR_APPROVAL" if not approved else "APPROVED_PREFLIGHT",
            "input_files": count, "plan_sha256": PIN, "runner_sha256": runner,
            "generation": "NOT_RUN"}


def prepare(plan: dict[str, Any]) -> None:
    """Reserve private output and journal; partial preparation blocks retry."""
    fresh(plan)
    output = Path(plan["output"])
    for p in (Path(plan["attempt"]), output, output / "export",
              output / "export-journal"):
        p.mkdir(mode=0o700)
        private_directory(p)
        io.sync_directory(p.parent)


def command(plan: dict[str, Any], jail: Path) -> tuple[str, ...]:
    """Return only the reviewed launcher command for the fixed candidate."""
    private_directory(jail)
    require(jail.parent == Path("/tmp") and jail.name.startswith("usp-478-"))
    require(not list(jail.iterdir()))
    launcher = ROOT / plan["launcher"]["path"]
    return ("/usr/bin/unshare", "-m", "-n", "--pid", "--fork",
            "--kill-child=SIGKILL", "--propagation", "private",
            "/bin/bash", str(launcher), str(jail), plan["output"])


def verify_output(plan: dict[str, Any]) -> int:
    """Validate the private export manifest and required source artifacts."""
    output = Path(plan["output"])
    journal = output / "export-journal"
    require(read_private(journal / "INTENT") == b"EXPORT_V1\n")
    require(absent(io.staged_path(journal / "RESULT")))
    data = json.loads(read_private(journal / "RESULT"))
    require(data["schema"] == "usp-478-export-v1" and data["status"] == "EXPORTED")
    files = data["files"]
    require(data["bytes"] == sum(x["bytes"] for x in files.values()))
    require(0 < data["bytes"] <= plan["quota_bytes"])
    verify(output / "export", files, set(data["directories"]))
    build = ".esphome/build/usp-esphome-migration-preview-0-115-478/"
    required = {build + n for n in ("src/main.cpp", "CMakeLists.txt",
                                    "src/CMakeLists.txt")}
    require(required <= files.keys())
    require(all(files[n]["bytes"] > 0 for n in required))
    return len(files)


def launch(plan_pin: str, runner_pin: str) -> dict[str, Any]:
    """Consume a single approved attempt; never resume or repeat generation."""
    require(plan_pin == PIN and runner_pin == sha256(read_private(SELF)).hexdigest())
    old_gate()
    with locked(LOCK):
        plan, old = load()
        check_approval(Path(plan["approval"]), plan_pin, runner_pin)
        fresh(plan)
        locked_inputs(plan, old)
        prepare(plan)
    with tempfile.TemporaryDirectory(prefix="usp-478-", dir="/tmp") as temp:
        jail = Path(temp)
        attempt = Attempt(Path(plan["attempt"]), LOCK, PIN)

        def preflight() -> None:
            """Repeat admission after reservation, before durable launch."""
            current, current_old = load()
            require(current == plan)
            require(sha256(read_private(SELF)).hexdigest() == runner_pin)
            check_approval(Path(plan["approval"]), plan_pin, runner_pin)
            locked_inputs(current, current_old)
            require(not list(Path(plan["attempt"]).iterdir()))
            out = Path(plan["output"])
            require(set(out.iterdir()) == {out / "export", out / "export-journal"})
            for p in out.iterdir():
                private_directory(p)
                require(not list(p.iterdir()))
            require(not list(jail.iterdir()))

        status = attempt.run(command(plan, jail), ENV, preflight,
                             plan["timeout_seconds"], plan["log_limit_bytes"])
        require(status == "EXIT_OK")
    with locked(LOCK):
        require(attempt.status() == "EXIT_OK")
        count = verify_output(plan)
        locked_inputs(plan, old, reserve=False)
    return {"status": "PRIVATE_GENERATION_EXPORT_PASS", "files": count,
            "generation": "EXIT_OK", "plan_sha256": PIN,
            "runner_sha256": runner_pin}


def main() -> int:
    """Check by default; require both pins and owner record for generation."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--generate", action="store_true")
    modes.add_argument("--check-only", action="store_true")
    parser.add_argument("--approve-plan")
    parser.add_argument("--approve-runner")
    args = parser.parse_args()
    try:
        if args.generate:
            require(bool(args.approve_plan and args.approve_runner))
            result = launch(args.approve_plan, args.approve_runner)
        else:
            require(not args.approve_plan and not args.approve_runner)
            result = check_only()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        logger.error("CODEGEN478_ADMISSION=BLOCKED_OR_UNCERTAIN")
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
