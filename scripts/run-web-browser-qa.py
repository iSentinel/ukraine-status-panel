#!/usr/bin/env python3
"""Run a fixed offline Web UI browser matrix with private evidence."""

import argparse
from datetime import datetime, timezone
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
from engineering_qa_events import file_identity, evidence_inventory, verify_inventory

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT.parent / ".qa-tools"
NODE = TOOLS / "node/bin/node"
BROWSERS = TOOLS / "playwright"
UNSHARE = "/usr/bin/unshare"
ASSETS = ("firmware/webui/usp-web-ui.src.js", "firmware/webui/usp-web-ui.js")
FIXTURES = {
    "web-form-browser": "WEB_FORM_BROWSER=PASS",
    "web-setup-sse-browser": "F_W3_SETUP_SSE_BROWSER=PASS",
    "web-address-hit-browser": "FW4_ADDRESS_HIT=PASS",
    "web-address-privacy-browser": "FW11_ADDRESS_PRIVACY=PASS",
    "web-reset-confirm-browser": "FW5_RESET_BROWSER=PASS",
    "web-backup-roundtrip-browser": "FW6_BACKUP_ROUNDTRIP=PASS",
    "web-page-language-browser": "FW7_PAGE_LANGUAGE_BROWSER=PASS",
    "web-storage-browser": "FW9_STORAGE_BROWSER=PASS",
    "web-ssid-bidi-browser": "FW10_SSID_BIDI=PASS",
    "web-ui-r10-browser": "R10_BROWSER=PASS",
    "web-viewport-browser": "WEB_VIEWPORT_BROWSER=PASS",
    "web-layout-browser": "R10_WEB_BROWSER=PASS",
}


def matrix(profile: str) -> list[tuple[str, str, str]]:
    """Select only reviewed fixed fixture and asset pairs."""
    if profile not in ("smoke", "full"):
        raise ValueError("Unknown browser profile")
    names = FIXTURES if profile == "full" else ("web-viewport-browser",)
    return [(f"{name}-{index}", name, asset)
            for index, asset in enumerate(ASSETS) for name in names]


def environment(out: Path) -> dict[str, str]:
    """Use a minimal environment and private browser scratch directory."""
    scratch = out / "scratch"
    scratch.mkdir(mode=0o700)
    return {"PATH": "/usr/bin:/bin", "HOME": str(scratch),
            "TMPDIR": str(scratch), "LANG": "C.UTF-8",
            "PLAYWRIGHT_BROWSERS_PATH": str(BROWSERS),
            "USP_RUN_LIVE": "0", "USP_RUN_ALERT_CACHE": "0"}


def write_json(path: Path, value: dict[str, Any]) -> None:
    """Write an exclusive, synchronized JSON artifact."""
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def source_inventory(cases: list[tuple[str, str, str]]) -> dict[str, Any]:
    """Hash the selected fixtures, assets and direct runner inputs."""
    names = {asset for _, _, asset in cases}
    names.update(f"tests/{name}.cjs" for _, name, _ in cases)
    names.update(("firmware/webui/usp-web-ui.css",
                  "tools/web-ui/package-lock.json",
                  "tools/web-ui/node_modules/playwright/package.json",
                  "tools/web-ui/node_modules/playwright-core/browsers.json",
                  "scripts/run-web-browser-qa.py",
                  "scripts/engineering_qa_capture.py",
                  "scripts/engineering_qa_events.py"))
    return {name: file_identity(ROOT / name) for name in sorted(names)}


def preflight(out: Path, env: dict[str, str]) -> bool:
    """Require a distinct network namespace with no non-loopback interfaces."""
    parent = os.readlink("/proc/self/ns/net")
    probe = ("import os,json,socket; print(json.dumps({'net':os.readlink("
             "'/proc/self/ns/net'),'interfaces':[name for _,name in socket.if_nameindex()]}))")
    log = out / "isolation.private.log"
    code, reason = capture([UNSHARE, "-n", sys.executable, "-c", probe],
                           ROOT, env, log, limit=16384, timeout=10)
    if code != 0 or reason != "exit":
        return False
    result = json.loads(log.read_text())
    if result["net"] == parent or result["interfaces"] != ["lo"]:
        return False
    version, reason = capture([str(NODE), "--version"], ROOT, env,
                              out / "node.private.log", limit=16384,
                              timeout=10)
    return version == 0 and reason == "exit" and BROWSERS.is_dir()


def verdict(code: int | None, reason: str, log: Path, marker: str) -> bool:
    """Require process success and the fixture's explicit terminal marker."""
    if code != 0 or reason != "exit":
        return False
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return bool(lines and (lines[-1] == marker or
                           lines[-1].startswith(marker + " ")))


def run_case(case: tuple[str, str, str], out: Path,
             env: dict[str, str]) -> dict[str, Any]:
    """Execute a single reviewed fixture in a new network namespace."""
    ident, name, asset = case
    started = time.monotonic()
    log = out / f"{ident}.private.log"
    command = [UNSHARE, "-n", str(NODE), f"tests/{name}.cjs",
               "--script", asset]
    code, reason = capture(command, ROOT, env, log, timeout=75)
    passed = verdict(code, reason, log, FIXTURES[name])
    result = {"id": ident, "fixture": name, "asset": asset,
              "exit_code": code, "reason": reason if reason != "exit" or code != 0 or passed
              else "missing_pass_marker", "status": "PASS" if passed else "FAIL",
              "duration_s": round(time.monotonic() - started, 6)}
    logger.info("BROWSER_CASE={} status={}", ident, result["status"])
    return result


def write_junit(out: Path, results: list[dict[str, Any]]) -> None:
    """Record one JUnit testcase for each executed browser case."""
    suite = ET.Element("testsuite", name="web-browser-offline",
                       tests=str(len(results)),
                       failures=str(sum(x["status"] != "PASS" for x in results)))
    for row in results:
        case = ET.SubElement(suite, "testcase", name=row["id"],
                             time=str(row["duration_s"]))
        if row["status"] != "PASS":
            ET.SubElement(case, "failure", message=row["reason"])
    with (out / "junit.xml").open("xb") as stream:
        ET.ElementTree(suite).write(stream, encoding="utf-8",
                                    xml_declaration=True)
        stream.flush()
        os.fsync(stream.fileno())


def finish(out: Path, profile: str, cases: list[tuple[str, str, str]],
           results: list[dict[str, Any]], before: dict[str, Any]) -> int:
    """Require complete case inventory and unchanged direct source inputs."""
    unchanged = before == source_inventory(cases)
    passed = ([row["id"] for row in results] == [row[0] for row in cases]
              and unchanged
              and all(row["status"] == "PASS" for row in results))
    status = "PASS" if passed else "FAIL"
    write_json(out / "summary.json", {
        "schema": "usp-web-browser-qa-v1", "profile": profile,
        "utc": datetime.now(timezone.utc).isoformat(), "status": status,
        "network_namespace_isolated": True, "source_unchanged": unchanged,
        "cases": results, "hardware": "NOT_RUN", "release_go": False})
    write_junit(out, results)
    expected = ("source.json", "isolation.private.log", "node.private.log",
                "summary.json", "junit.xml") + tuple(
                    f"{ident}.private.log" for ident, _, _ in cases)
    inventory = evidence_inventory(out, expected)
    write_json(out / "manifest.json", {"files": inventory})
    recorded = json.loads((out / "manifest.json").read_text())
    verify_inventory(out, expected, recorded["files"])
    write_json(out / "completion.json", {
        "schema": "usp-web-browser-completion-v1", "status": status,
        "exit_code": 0 if passed else 1,
        "manifest": file_identity(out / "manifest.json"),
        "release_go": False})
    fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return 0 if passed else 1


def main() -> int:
    """Run smoke or full matrix; 0 PASS, 1 FAIL, 3 blocked preflight."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    logger.remove()
    logger.add(sys.stderr, format="{message}", diagnose=False, backtrace=False)
    os.umask(0o077)
    out = args.output.absolute()
    try:
        out.mkdir(mode=0o700)
        env = environment(out)
        if not preflight(out, env):
            write_json(out / "blocked.json", {"status": "BLOCKED",
                       "reason": "isolation_or_toolchain", "release_go": False})
            logger.error("BROWSER_QA=BLOCKED isolation_or_toolchain")
            return 3
        cases = matrix(args.profile)
        before = source_inventory(cases)
        write_json(out / "source.json", before)
        results = [run_case(case, out, env) for case in cases]
        return finish(out, args.profile, cases, results, before)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        logger.error("BROWSER_QA=FAIL incomplete_evidence_or_execution")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
