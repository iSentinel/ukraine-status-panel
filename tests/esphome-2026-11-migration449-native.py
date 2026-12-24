#!/usr/bin/env python3
"""Verify ESPHome 2026.11.0 isolated firmware source and OTA safety."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/esphome-2026.11.0-migration-20261119"
OVERLAY = ROOT / "migrations/esphome-2026.11.0/components"


def fail_on(predicate: bool, message: str) -> None:
    """Reject an unsafe regression or forged saved build evidence."""
    if not predicate:
        raise ValueError(message)


def verify_overlay() -> None:
    """Compare privileged APIs and retained authentication safeguards."""
    http = (OVERLAY / "web_server_idf/web_server_idf.h").read_text()
    backend = (OVERLAY / "web_server_idf/web_server_idf.cpp").read_text()
    captive = (OVERLAY / "captive_portal/__init__.py").read_text()
    base = OVERLAY / "web_server_base"
    fail_on(http.count("bool detail_all") == 2, "SSE API is not strict")
    fail_on(http.count("= delete;") >= 2, "Old SSE API can convert to bool")
    fail_on("if (!detail_all && !this->entities_iterator_.completed())" in backend,
            "SSE state may precede initial entity details")
    fail_on("ota.web_server" not in captive, "Web OTA was enabled by autoload")
    for name in ("origin_policy.h", "owned_credentials.h"):
        expected = (ROOT / "components/web_server_base" / name).read_bytes()
        fail_on((base / name).read_bytes() == expected,
                f"Authorization or Origin policy changed: {name}")
    fail_on("if (this->active_) return;" in
            (OVERLAY / "captive_portal/captive_portal.cpp").read_text(),
            "Captive portal allows duplicate starts")


def verify_evidence(record: dict) -> int:
    """Bind all generated candidate files to the frozen build receipt."""
    fail_on(record["status"] == "FULL_BUILD_PASS_PHYSICAL_RELEASE_NO_GO",
            "Build status was not the approved source-only state")
    fail_on(record["esphome"] == "2026.11.0", "Wrong ESPHome")
    fail_on(record["custom_lvgl_version"] == "9.5.0", "Unreviewed LVGL change")
    fail_on(record["ota_attempts"] == 0 and record["release_go"] is False,
            "Hardware deployment was incorrectly authorized")
    for name, expected in record["migration_file_sha256"].items():
        fail_on(sha256((ROOT / name).read_bytes()).hexdigest() == expected,
                f"Migration file changed: {name}")
    for name, image in record["images"].items():
        path = ROOT / image["frozen_path"]
        fail_on(path.stat().st_size == image["bytes"] and
                sha256(path.read_bytes()).hexdigest() == image["sha256"],
                f"Frozen {name} was changed")
    return len(record["migration_file_sha256"]) + len(record["images"])


def test_negative(record: dict) -> int:
    """Require a substituted release or source hash to fail."""
    fake = dict(record, release_go=True)
    try:
        verify_evidence(fake)
    except ValueError:
        pass
    else:
        raise AssertionError("False owner approval accepted")
    bad = dict(record, migration_file_sha256=dict(record["migration_file_sha256"]))
    name = next(iter(bad["migration_file_sha256"]))
    bad["migration_file_sha256"][name] = "0" * 64
    try:
        verify_evidence(bad)
    except ValueError:
        pass
    else:
        raise AssertionError("Tampered migration input accepted")
    return 2


def main() -> None:
    """Run host-only integrity and fail-closed regression checks."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    record = json.loads((BASE / "frozen-449/build-evidence.json").read_text())
    verify_overlay()
    pinned = verify_evidence(record)
    rejected = test_negative(record)
    logger.info("ESPHOME11_MIGRATION449_NATIVE=PASS pinned={} "
                "negative_mutations={} physical_release=NO_GO ota=0",
                pinned, rejected)


if __name__ == "__main__":
    main()
