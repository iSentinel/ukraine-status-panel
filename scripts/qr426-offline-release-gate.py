#!/usr/bin/env python3
"""Audit saved QR426 production proof without accepting or deploying firmware."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/0.115.426-dev-map-localize-cache-20261114"
QA = BASE / "production-profile-qualification"
SOURCE = ROOT / "firmware/ukraine-status-panel-map-localize-cache-source-0.115.426-dev.yaml"
PROD = ROOT / "firmware/ukraine-status-panel-map-localize-cache-production-source-0.115.426-dev.yaml"
WRAPPER = ROOT / "firmware/ukraine-status-panel-map-localize-cache-production-0.115.426-dev.yaml"
EXPECTED_SOURCE = "87023a3e8d9f39ddadd84de7f5737249bdd8678ba2fd620435a92594d4ca5aa6"
EXPECTED_IMAGE = "ce998d78c054618122cbcb1bf03d2e7290d1b40bcb70f7a6673f7852803c6094"
VERSION = "0.115.426-dev"


def file_hash(path):
    """Hash a concrete regular file; reject missing and linked evidence."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or linked evidence: {path}")
    return sha256(path.read_bytes()).hexdigest()


def load_json(path):
    """Load locally archived evidence without network access."""
    file_hash(path)
    return json.loads(path.read_text(encoding="utf-8"))


def require(test, reason):
    """Raise one explicit invalid-evidence condition."""
    if not test:
        raise ValueError(reason)


def generator():
    """Load the established source-level production action stripper."""
    path = ROOT / "scripts/generate-private-production.py"
    spec = importlib.util.spec_from_file_location("qr426_prod_gate_generator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_profile(projection, compiled):
    """Require version-bound zero-action bytes and the exact SHA provenance."""
    require(projection["target_version"] == VERSION, "PROFILE_WRONG_VERSION")
    require(file_hash(SOURCE) == EXPECTED_SOURCE, "PARENT_SOURCE_CHANGED")
    require(projection["parent_source_sha256"] == EXPECTED_SOURCE,
            "PARENT_PROVENANCE_MISMATCH")
    require(file_hash(PROD) == projection["generated_source_sha256"],
            "PRODUCTION_SOURCE_CHANGED")
    require(file_hash(WRAPPER) == projection["wrapper_sha256"],
            "WRAPPER_CHANGED")
    module = generator()
    require(PROD.read_text() == module.generate(SOURCE.read_text()),
            "PROJECTION_NOT_EXACT")
    require(len(module.action_names(PROD.read_text())) == 0,
            "PRODUCTION_ACTIONS_EXPOSED")
    require(projection["ordinary_actions"] == 0
            and compiled["production_actions"] == 0,
            "PRODUCTION_API_COUNT_NOT_ZERO")
    require("  encryption:\n    key: !secret api_encryption_key"
            in PROD.read_text(), "NATIVE_API_ENCRYPTION_MISSING")
    return True


def verify_build(compiled, final):
    """Require actual archived compiler output and unsigned image identity."""
    require(compiled["version"] == final["source_version"] == VERSION,
            "BUILD_VERSION_MISMATCH")
    require(compiled["build_exit"] == final["compile_exit"] == 0,
            "BUILD_NOT_PASS")
    require(compiled["signed"] is False and compiled["ota_attempts"] == 0,
            "BUILD_UNEXPECTEDLY_DEPLOYED_OR_SIGNED")
    require((QA / "build.exit").read_text().strip() == "0", "BUILD_EXIT_NOT_ZERO")
    require((QA / "build-input-before.sha256").read_bytes()
            == (QA / "build-input-after.sha256").read_bytes(),
            "BUILD_HASH_DRIFT")
    image = QA / "frozen-unsigned-production/firmware.ota.bin"
    require(file_hash(image) == EXPECTED_IMAGE, "IMAGE_SHA256_CHANGED")
    require(compiled["images"]["firmware.ota.bin"]["sha256"]
            == final["production_image_sha256"] == EXPECTED_IMAGE,
            "MANIFEST_IMAGE_MISMATCH")
    require(image.stat().st_size == compiled["images"]["firmware.ota.bin"]["bytes"],
            "IMAGE_SIZE_CHANGED")
    return True


def verify_regression(final):
    """Require the correct successful rerun, not the saved initial QA failure."""
    suite = final["host_regression"]
    require(suite["positions"] == 488 and suite["passed"] == 472
            and suite["planned_skips"] == 16 and suite["exit"] == 0,
            "HOST488_NOT_COMPLETE")
    require((QA / "host488-lintfixed.exit").read_text().strip() == "0",
            "HOST488_EXIT_NOT_ZERO")
    lines = (QA / "host488-lintfixed.log").read_text().splitlines()
    require(lines[-1] == "Regression suite: PASS", "HOST488_NO_PASS_SUMMARY")
    require(sum(row.startswith("==> ") for row in lines) == 488,
            "HOST488_MARKER_COUNT")
    require(sum("SKIP:" in row for row in lines) == 16, "HOST488_SKIP_COUNT")
    require((QA / "host488-lintfixed-before.sha256").read_bytes()
            == (QA / "host488-lintfixed-after.sha256").read_bytes(),
            "HOST488_SOURCE_IMAGE_DRIFT")
    require("STATIC_TEST_VERSION_SAFETY=PASS" in "\n".join(lines),
            "HOST488_VERSION_GUARD_MISSING")
    return True


def verify_impact(impact, projection, state):
    """Keep external-client and visual blockers explicit and version bound."""
    require(impact["source_version"] == VERSION
            and impact["source_sha256"] == EXPECTED_SOURCE,
            "API_MATRIX_WRONG_VERSION")
    require(impact["engineering_actions"] == 93
            and impact["operational_actions"] == 20
            and impact["ordinary_production_actions"] == 0,
            "API_MATRIX_INCONSISTENT")
    require(sum(impact["operational_groups"].values()) == 20,
            "API_GROUP_COUNT_INVALID")
    require(len(impact["operational_entries"]) == 20,
            "API_ENTRY_COUNT_INVALID")
    require(projection["other_actions"] == 20
            and projection["qa_actions"] == 73,
            "PROJECTION_ACTION_SPLIT_CHANGED")
    require(impact["external_automation_consumers"] == "NOT_CHECKED",
            "UNREVIEWED_EXTERNAL_API_STATUS_CHANGED")
    require(state["physical_device_version_actual"] == VERSION
            and state["accepted_version"] == "0.115.414-dev",
            "CHECKPOINT_VERSION_MISMATCH")
    return True


def verify_saved_identity(state):
    """Validate a past signed Native API readback, not new device contact."""
    stored = state["recent_physical_identity"]
    path = ROOT / stored["evidence"]
    data = load_json(path)
    require(stored["version"] == data["version"] == VERSION,
            "SAVED_IDENTITY_VERSION_MISMATCH")
    require(file_hash(path) == stored["sha256"], "SAVED_IDENTITY_HASH_MISMATCH")
    require(data["build"] == "2026-11-14 03:18:25 +0200",
            "SAVED_IDENTITY_BUILD_MISMATCH")
    return True


def verify_rollback():
    """Check all four accepted rollback artifacts without device writes."""
    root = ROOT / "artifacts/0.115.414-esphome102-no-jaam"
    manifest = load_json(root / "frozen-manifest.json")
    require(manifest["version"] == "0.115.414-dev"
            and len(manifest["checksums"]) == 4,
            "ROLLBACK_MANIFEST_INCOMPLETE")
    for name, expected in manifest["checksums"].items():
        require(file_hash(root / "frozen" / name) == expected,
                "ROLLBACK_SHA_MISMATCH")
    return True


def integrity_checks(projection, compiled, final, impact, state):
    """Verify all mandatory archived evidence before assigning any readiness."""
    return {
        "exact_qr426_profile": verify_profile(projection, compiled),
        "isolated_unsigned_compile": verify_build(compiled, final),
        "host488_source_only": verify_regression(final),
        "api_impact_inventory": verify_impact(impact, projection, state),
        "saved_physical_identity_not_fresh": verify_saved_identity(state),
        "accepted_rollback_414": verify_rollback(),
    }


def readiness_blockers(state, impact, final, compiled):
    """Explain missing field proofs, never synthesize owner acceptance."""
    blocked = [
        "fresh_shelly_power_go_missing",
        "owner_qr426_map_optical_retest_missing",
        "twenty_operational_api_external_consumers_unchecked",
        "exact_production_image_not_signed",
        "version_specific_formal_release_approval_missing",
        "production_live_browser_acceptance_missing",
    ]
    require(impact["external_automation_consumers"] == "NOT_CHECKED",
            "EXTERNAL_STATUS_UNEXPECTED")
    require(state["qr426_map_label_cache_20261114"]["physical_optical_fix_verified"]
            is False, "OPTICAL_STATUS_UNEXPECTED")
    require(final["owner_power"] == "OFF_SHELLY_OFFLINE", "OUTAGE_EVIDENCE_CHANGED")
    require(compiled["signed"] is False, "UNEXPECTED_SIGNATURE_STATUS")
    return blocked


def assess():
    """Return read-only NO_GO even when integrity proof is unavailable."""
    now = datetime.now(timezone.utc).isoformat()
    base = {"candidate_version": VERSION, "status": "NO_GO",
            "release_promoted": False, "may_accept_release": False,
            "device_calls": 0, "ota_attempts": 0, "checked_at_utc": now}
    try:
        projection = load_json(QA / "source-only-projection.json")
        compiled = load_json(QA / "compiled-production-source-only.json")
        final = load_json(QA / "qr426-production-offline-host488-final-20261114.json")
        impact = load_json(QA / "api-consumer-impact-matrix.json")
        state = load_json(ROOT / ".work-state/firmware-progress.json")
        checks = integrity_checks(projection, compiled, final, impact, state)
        blockers = readiness_blockers(state, impact, final, compiled)
        base.update({"source_integrity": "PASS", "checks": checks,
                     "blockers": blockers, "power": "OWNER_OFFLINE",
                     "optical": "NOT_ATTESTED", "api_external": "NOT_TESTED"})
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        base.update({"source_integrity": "FAIL_CLOSED", "checks": {},
                     "blockers": ["source_evidence_invalid"],
                     "error": f"{type(error).__name__}: {error}"[:220]})
    return base


def main():
    """Print bounded status and optionally persist an exclusive private report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New private JSON report")
    args = parser.parse_args()
    report = assess()
    if args.output:
        raw = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode()
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as result:
            result.write(raw)
            result.flush()
            os.fsync(result.fileno())
    logger.info("QR426_RELEASE_GATE={} integrity={} blockers={} no_device=true",
                report["status"], report["source_integrity"], report["blockers"])


if __name__ == "__main__":
    main()
