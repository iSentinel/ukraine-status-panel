#!/usr/bin/env python3
"""Run selected offline engineering checks with private JSON/JUnit evidence."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
from xml.etree import ElementTree as ET

from loguru import logger

from engineering_qa_capture import capture
from engineering_qa_events import (event_json, evidence_inventory,
                                   file_identity, read_evidence_json,
                                   verify_inventory)

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("ENG-AST-TEST", "tests/engineering-code-audit-native.py"),
    ("ENG-EVIDENCE-TEST", "tests/engineering-qa-events-native.py"),
    ("ENG-CI-PIN", "tests/ci-release-integrity-native.py"),
    ("ENG-CI-DEPS", "tests/ci-regression-dependency.py"),
    ("ENG-LIVE-DENY", "tests/regression-live-gate-static.py"),
    ("ENG-REGISTRATION", "tests/regression-critical-registration-static.py"),
)


def _json(path: Path, value: dict[str, Any]) -> None:
    """Publish an exclusive report, never overwrite a previous run."""
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _run(case: str, command: list[str], out: Path,
         env: dict[str, str]) -> dict[str, Any]:
    """Capture one finite process and preserve its actual exit status."""
    started = time.monotonic()
    try:
        actual, reason = capture(command, ROOT, env, out / f"{case}.private.log")
    except (OSError, ValueError, subprocess.SubprocessError):
        actual, reason = None, "execution_error"
    code = actual if reason == "exit" else {
        "timeout": 124, "execution_error": 125, "output_limit": 126}[reason]
    return {"id": case, "exit_code": code, "child_exit_code": actual,
            "reason": reason, "status": "PASS" if code == 0 else "FAIL",
            "duration_s": round(time.monotonic() - started, 6)}


def _junit(path: Path, results: list[dict[str, Any]]) -> None:
    """Report every executed gate, including blocked prerequisites."""
    suite = ET.Element("testsuite", name="engineering-selected-offline",
                       tests=str(len(results)),
                       failures=str(sum(x["status"] == "FAIL" for x in results)),
                       skipped=str(sum(x["status"] == "BLOCKED" for x in results)))
    for result in results:
        case = ET.SubElement(suite, "testcase", name=result["id"],
                             time=str(result["duration_s"]))
        if result["status"] == "FAIL":
            ET.SubElement(case, "failure", message=result["reason"])
        elif result["status"] == "BLOCKED":
            ET.SubElement(case, "skipped", message=result["reason"])
    with path.open("xb") as stream:
        ET.ElementTree(suite).write(stream, encoding="utf-8",
                                    xml_declaration=True)
        stream.flush()
        os.fsync(stream.fileno())


def _inventory() -> dict[str, Any]:
    """Record the actual revision and package set, not an assumed lock."""
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                         capture_output=True, check=True, timeout=10)
    dirty = subprocess.run(["git", "status", "--porcelain", "-z"], cwd=ROOT,
                           capture_output=True, check=True, timeout=30)
    packages = sorted((x.metadata["Name"], x.version)
                      for x in importlib.metadata.distributions()
                      if x.metadata.get("Name"))
    return {"head": git.stdout.decode().strip(),
            "dirty": bool(dirty.stdout), "status_sha256": sha256(dirty.stdout).hexdigest(),
            "python": sys.version.split()[0], "packages": packages}


def _audit_state(report: dict[str, Any], exit_code: int) -> tuple[bool, bool]:
    """Validate the audit fields used to decide the selected QA outcome."""
    if (report["schema"] != "usp-python-audit-v1"
            or type(report["errors"]) is not list
            or type(report["exit_code"]) is not int
            or report["exit_code"] != exit_code):
        raise ValueError("Invalid audit report")
    delta = report["delta"]
    fields = ("new", "resolved", "new_missing", "restored_paths")
    if (type(delta) is not dict or type(delta["baseline_reviewed"]) is not bool
            or any(type(delta[name]) is not list for name in fields)):
        raise ValueError("Invalid audit delta")
    clean = not report["errors"] and not any(delta[name] for name in fields)
    return clean, delta["baseline_reviewed"]


def _audit(out: Path, env: dict[str, str]) -> dict[str, Any]:
    """Run the exact AST gate and distinguish unresolved baseline review."""
    path = out / "code-audit.json"
    result = _run("ENG-AST", [sys.executable,
                  "scripts/engineering-code-audit.py",
                  "--baseline", "config/code-audit-baseline.json",
                  "--output", str(path)], out, env)
    if result["reason"] != "exit":
        return result
    try:
        clean, reviewed = _audit_state(read_evidence_json(path),
                                       result["exit_code"])
        if result["exit_code"] == 1 and clean and not reviewed:
            result.update(status="BLOCKED", reason="baseline_review_pending")
        elif result["exit_code"] == 0 and not (clean and reviewed):
            raise ValueError("Invalid successful audit")
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        result.update(status="FAIL", reason="invalid_report")
    return result


def _required_files() -> tuple[str, ...]:
    """Return the fixed selected-suite evidence inventory."""
    return ("source-toolchain.json", "code-audit.json") + tuple(
        f"{case}.private.log" for case, _ in CASES) + ("ENG-AST.private.log",)


def _receipt(out: Path, status: str) -> None:
    """Recheck expected files and publish a separate completion marker."""
    expected = _required_files() + ("summary.json", "junit.xml")
    inventory = evidence_inventory(out, expected)
    manifest = out / "evidence-manifest.json"
    _json(manifest, {"schema": "usp-engineering-evidence-v1", "files": inventory})
    recorded = read_evidence_json(manifest)
    if recorded.get("schema") != "usp-engineering-evidence-v1":
        raise ValueError("Invalid evidence manifest")
    verify_inventory(out, expected, recorded["files"])
    _json(out / "completion.json", {
        "schema": "usp-engineering-completion-v1",
        "status": status,
        "exit_code": {"PASS": 0, "FAIL": 1, "BLOCKED": 3}[status],
        "manifest": file_identity(manifest),
        "release_go": False})
    descriptor = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _finish(out: Path, results: list[dict[str, Any]], started: float) -> int:
    """Publish reports; only a complete receipt and exit establish success."""
    status = "FAIL" if any(x["status"] == "FAIL" for x in results) else (
        "BLOCKED" if any(x["status"] == "BLOCKED" for x in results) else "PASS")
    for result in results:
        logger.info(event_json(result["id"], result["status"],
                               result["reason"], result["duration_s"]))
    try:
        evidence_inventory(out, _required_files())
    except (OSError, ValueError):
        status = "FAIL"
    try:
        _junit(out / "junit.xml", results)
        _json(out / "summary.json", {"schema": "usp-engineering-selected-v1",
              "recorded_utc": datetime.now(timezone.utc).isoformat(),
              "status": status, "cases": results, "hardware": "NOT_RUN",
              "full_regression": "NOT_RUN", "release_go": False})
        _receipt(out, status)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        logger.error(event_json("ENG-SELECTED", "FAIL", "evidence_error",
                                time.monotonic() - started))
        return 1
    logger.info(event_json("ENG-SELECTED", status, "completed",
                           time.monotonic() - started))
    return {"PASS": 0, "FAIL": 1, "BLOCKED": 3}[status]



def main() -> int:
    """Exit 0 selected gate PASS, 1 failure, 3 blocked; no live QA."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = time.monotonic()
    logger.remove()
    logger.add(sys.stderr, format="{message}", diagnose=False, backtrace=False)
    out = args.output.absolute()
    os.umask(0o077)
    out.mkdir(mode=0o700)
    env = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")
           if key in os.environ}
    env.update(USP_RUN_LIVE="0", USP_RUN_BROWSER="0",
               USP_RUN_ALERT_CACHE="0", PYTHONDONTWRITEBYTECODE="1")
    _json(out / "source-toolchain.json", _inventory())
    results = [_run(case, [sys.executable, file], out, env)
               for case, file in CASES]
    results.append(_audit(out, env))
    return _finish(out, results, started)


if __name__ == "__main__":
    raise SystemExit(main())
