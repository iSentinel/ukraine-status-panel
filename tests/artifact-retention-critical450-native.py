#!/usr/bin/env python3
"""Guard QR423, installed .441 and frozen ESPHome .450 archival evidence."""

import argparse
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "scripts/artifact-retention-cleanup.py"
MANIFEST = ROOT / ("artifacts/esphome-2026.11.0-lvgl96-"
                   "preview450-20261119/"
                   "retention-after-critical-protection-dryrun-20261119.json")
ROOTS = frozenset({
    "0.115.423-dev-qr-preview-20261113-0312",
    "build-cache-clean-20261118",
    "esphome-2026.11.0-lvgl96-preview450-20261119",
    "esphome-2026.11.0-migration-20261119",
    "silhouettes-441-20261118",
})
REQUIRED = frozenset({
    "0.115.423-dev-qr-preview-20261113-0312/"
    "qr423-buildtree-provenance-first.json",
    "build-cache-clean-20261118/qr423-historical-audit.json",
    "esphome-2026.11.0-lvgl96-preview450-20261119/"
    "frozen-450/build-evidence.json",
    "esphome-2026.11.0-lvgl96-preview450-20261119/"
    "frozen-450/firmware.ota.bin",
    "esphome-2026.11.0-lvgl96-preview450-20261119/"
    "offline-cross-stage-final-20261119.json",
    "esphome-2026.11.0-migration-20261119/frozen-449/build-evidence.json",
    "silhouettes-441-20261118/owner-map-visual.json",
})


def import_policy():
    """Load the actual retention policy without executing its CLI."""
    spec = importlib.util.spec_from_file_location("critical_retention", POLICY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(keep: set, required: tuple, report: dict) -> None:
    """Require explicit permanent KEEP independent of file freshness."""
    if not ROOTS.issubset(keep) or not REQUIRED.issubset(set(required)):
        raise ValueError("Current panel, QR423 or .450 evidence not protected")
    names = {row["name"]: row for row in report["entries"]}
    for name in ROOTS:
        if names.get(name, {}).get("action") != "KEEP":
            raise ValueError("Release evidence marked as age-based cleanup")
    if (report.get("applied") is not False or
            report.get("release_apply_blocked") is not True):
        raise ValueError("Unexpected deletion or relaxed release guard")
    for file in REQUIRED:
        if file not in report["protected_sha256"]:
            raise ValueError("Critical input is not independently hashed")


def negative(module, report: dict) -> int:
    """Reject removal of either original history or current firmware proof."""
    rejected = 0
    for target in ("0.115.423-dev-qr-preview-20261113-0312",
                   "esphome-2026.11.0-lvgl96-preview450-20261119"):
        try:
            check(set(module.KEEP) - {target}, module.REQUIRED, report)
        except ValueError:
            rejected += 1
    if rejected != 2:
        raise ValueError("Unsafe removal of protected root passed")
    return rejected


def main() -> None:
    """Check the dry-run; never invoke the deletion operation."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = import_policy()
    report = json.loads(MANIFEST.read_text())
    check(module.KEEP, module.REQUIRED, report)
    current = module.protected_hashes()
    for relative, expected in report["protected_sha256"].items():
        if current.get(relative) != expected:
            raise ValueError(
                f"Stored release evidence SHA256 changed: {relative}"
            )
    rejected = negative(module, report)
    logger.info("ARTIFACT_RETENTION_CRITICAL450=PASS roots={} "
                "negative_mutations={} deletion=0", len(ROOTS), rejected)


if __name__ == "__main__":
    main()
