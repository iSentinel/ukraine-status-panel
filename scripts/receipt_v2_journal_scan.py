#!/usr/bin/env python3
"""Inspect V2 release transaction journals without changing project files."""

import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import tempfile

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load_engine():
    """Reuse the reviewed six-file journal reader without a write action."""
    path = ROOT / "scripts/receipt_v2_atomic.py"
    spec = importlib.util.spec_from_file_location("usp_v2_scan", path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def validate_root(root):
    """Allow the canonical project or a named disposable fixture only."""
    path = Path(root).resolve()
    scratch = Path(tempfile.gettempdir()).resolve()
    if path != ROOT.resolve():
        if path.parent != scratch or not path.name.startswith("usp-receipt-v2-"):
            raise ValueError("Unapproved journal scan root")
    if not path.is_dir():
        raise ValueError("Journal scan root is not a directory")
    return path


def validate_completed(engine, root, folder, record):
    """Require a finished journal to match its original or final bytes."""
    status = record["status"]
    before = status == "RECOVERED"
    if status not in ("RECOVERED", "COMMITTED"):
        return
    label = "before" if before else "after"
    for name, entry in record["entries"].items():
        expected = engine.saved_bytes(folder, entry, label)
        if engine.read_file(engine.safe_file(root, name)) != expected:
            raise ValueError(f"Completed journal differs from file: {name}")


def scan_one(engine, root, folder):
    """Report an incomplete or inconsistent journal without recovering it."""
    if not folder.is_dir() or folder.is_symlink():
        return {"name": folder.name, "status": "MANUAL_REVIEW_REQUIRED"}
    journal = folder / "journal.json"
    if not journal.is_file() or journal.is_symlink():
        return {"name": folder.name, "status": "MANUAL_REVIEW_REQUIRED"}
    try:
        record = engine.inspect(root, folder)
        status = record["status"]
        if status not in ("COMMITTED", "RECOVERED", "PREPARED", "COMMITTING"):
            raise ValueError("Unknown durable transaction status")
        validate_completed(engine, root, folder, record)
    except (KeyError, OSError, TypeError, ValueError) as error:
        logger.warning("V2_JOURNAL_SCAN_UNSAFE={} {}", folder.name, error)
        return {"name": folder.name, "status": "MANUAL_REVIEW_REQUIRED"}
    if status in ("PREPARED", "COMMITTING"):
        return {"name": folder.name, "status": "RECOVERY_REQUIRED"}
    return {"name": folder.name, "status": "RECORDED_" + status}


def summarize(rows):
    """Distinguish recovery needs from successfully recorded history."""
    kinds = {row["status"] for row in rows}
    if "MANUAL_REVIEW_REQUIRED" in kinds:
        return "MANUAL_REVIEW_REQUIRED"
    if "RECOVERY_REQUIRED" in kinds:
        return "RECOVERY_REQUIRED"
    if rows:
        return "CLEAN_RECORDED_HISTORY"
    return "CLEAN_NO_TRANSACTIONS"


def scan(root=ROOT):
    """Report journal state; never apply recovery or release acceptance."""
    root = validate_root(root)
    engine = load_engine()
    try:
        parent = engine.safe_folder(root, engine.TXNS)
        if not parent.exists():
            rows = []
        elif parent.is_dir():
            rows = [scan_one(engine, root, folder)
                    for folder in sorted(parent.iterdir())]
        else:
            rows = [{"name": "transaction-directory",
                     "status": "MANUAL_REVIEW_REQUIRED"}]
    except ValueError:
        rows = [{"name": "transaction-directory",
                 "status": "MANUAL_REVIEW_REQUIRED"}]
    return {
        "status": summarize(rows),
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "root_type": "production" if root == ROOT.resolve() else "fixture",
        "transactions": rows,
        "release_accepted_by_scan": False,
        "recovery_performed": False,
        "files_modified": False,
    }


def main():
    """Print a PASS/FAIL summary; optionally create an exclusive JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, help="New JSON report")
    args = parser.parse_args()
    report = scan(args.root)
    if args.output is not None:
        with args.output.open("x") as stream:
            stream.write(json.dumps(report, indent=2) + "\n")
    logger.info("RECEIPT_V2_JOURNAL_SCAN={} entries={}",
                report["status"], len(report["transactions"]))
    if report["status"] not in ("CLEAN_NO_TRANSACTIONS",
                                "CLEAN_RECORDED_HISTORY"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()

