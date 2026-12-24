#!/usr/bin/env python3
"""Inspect startup V2 journals; recovery is limited to disposable fixtures."""

import argparse
import importlib.util
import json
from pathlib import Path

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load(name, source):
    """Import reviewed local code without running its command line."""
    spec = importlib.util.spec_from_file_location(name, ROOT / source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scan_state(root):
    """Report pending, unsafe or fully completed V2 transaction history."""
    module = load("usp_boot_journal_scan", "scripts/receipt_v2_journal_scan.py")
    result = module.scan(root)
    if result["status"] == "MANUAL_REVIEW_REQUIRED":
        raise ValueError("Unsafe journal requires independent investigation")
    return result


def fixture_recovery(root, result):
    """Recover one tested disposable transaction under an exclusive lock."""
    engine = load("usp_boot_recovery_engine", "scripts/receipt_v2_atomic.py")
    safe = engine.fixture_guard(Path(root))
    if result["root_type"] != "fixture":
        raise ValueError("Production recovery is disabled")
    pending = [entry for entry in result["transactions"]
               if entry["status"] == "RECOVERY_REQUIRED"]
    if len(pending) > 1:
        raise ValueError("Multiple unfinished transactions require review")
    if not pending:
        return "NO_CHANGE"
    name = pending[0]["name"]
    if not name.isascii() or not name.replace("-", "").isalnum():
        raise ValueError("Unsafe transaction identifier")
    return engine.recover(safe, name)


def operate(root, recover_fixture=False):
    """Use read-only production inspection or isolated fixture recovery."""
    scanned = scan_state(root)
    if recover_fixture:
        status = fixture_recovery(root, scanned)
        verified = scan_state(root)
        if verified["status"] not in (
            "CLEAN_NO_TRANSACTIONS", "CLEAN_RECORDED_HISTORY"
        ):
            raise ValueError("Recovery has not restored clean journal state")
    else:
        status, verified = "INSPECTION_ONLY", scanned
    return {
        "status": verified["status"],
        "action": status,
        "root_type": verified["root_type"],
        "transactions": verified["transactions"],
        "production_release_accepted": False,
        "production_recovery_performed": False,
        "device_contact": False,
    }


def main():
    """Show PASS/FAIL; never expose a production recovery or apply option."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--recover-fixture", action="store_true",
        help="Recover exactly one incomplete transaction in a /tmp test root"
    )
    parser.add_argument("--output", type=Path, help="New JSON report")
    args = parser.parse_args()
    try:
        report = operate(args.root, args.recover_fixture)
        if args.output is not None:
            with args.output.open("x") as handle:
                handle.write(json.dumps(report, indent=2) + "\n")
        logger.info("V2_STARTUP_CHECK={} action={} root={}",
                    report["status"], report["action"], report["root_type"])
        if report["status"] in ("CLEAN_NO_TRANSACTIONS",
                                "CLEAN_RECORDED_HISTORY"):
            return
        raise ValueError("Incomplete transaction requires deliberate recovery")
    except (OSError, ValueError, TypeError, KeyError) as error:
        logger.error("V2_STARTUP_CHECK=BLOCKED {}", error)
        raise SystemExit(2) from error


if __name__ == "__main__":
    main()

