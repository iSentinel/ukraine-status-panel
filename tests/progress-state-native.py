#!/usr/bin/env python3
"""Exercise recovery consistency using disposable files; no device access."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "audit_progress", ROOT / "scripts/audit-progress-state.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_json(path, value):
    """Write only disposable fixture evidence."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + "\n")


def frozen_files(frozen):
    """Create a bounded set of disposable frozen-image fixtures."""
    names = (
        "firmware.ota.bin",
        "firmware.factory.bin",
        "firmware.elf",
        "sdkconfig",
    )
    checksums = {}
    for name in names:
        (frozen / name).write_text("sealed " + name)
        checksums[name] = hashlib.sha256(
            (frozen / name).read_bytes()
        ).hexdigest()
    return checksums


def accepted_state(root, frozen, manifest):
    """Build authoritative mirrors for one disposable accepted release."""
    checksums = manifest["checksums"]
    state = dict(
        installed_version=manifest["version"],
        installed_device_version=manifest["version"],
        accepted_version=manifest["version"],
        accepted_at=manifest["accepted_at"],
        accepted_source_fingerprint=manifest["source_fingerprint"],
        accepted_ota_sha256=checksums["firmware.ota.bin"],
        hardware_qualification=manifest["hardware_qualification_status"],
        source_version="0.115.294-dev",
        production_fingerprint="a" * 64,
        source_fingerprint="b" * 64,
        frozen_image_sha256=checksums["firmware.ota.bin"],
        active_jobs=["UART1"],
        current_stage="REVIEW-293-ACCEPTED",
        current_task="0.115.293-dev accepted while .294 is checked",
    )
    state["latest_hardware_checkpoint"] = dict(
        version=manifest["version"],
        source_fingerprint=manifest["source_fingerprint"],
        ota_sha256=checksums["firmware.ota.bin"],
    )
    state["accepted_candidates"] = [dict(version=manifest["version"])]
    state["frozen_image"] = dict(
        version=manifest["version"],
        path=str((frozen / "firmware.ota.bin").relative_to(root)),
        sha256=checksums["firmware.ota.bin"],
        source_fingerprint=manifest["source_fingerprint"],
    )
    return state


def fixture(root):
    """Represent an accepted image while a newer candidate is being checked."""
    base = root / "artifacts/0.115.293-test"
    frozen = base / "frozen"
    frozen.mkdir(parents=True)
    manifest = dict(
        version="0.115.293-dev",
        validation="hardware_accepted",
        source_fingerprint="a" * 64,
        checksums=frozen_files(frozen),
        accepted_at="2026-01-01T00:00:00+00:00",
        hardware_qualification_status="PASS_TEST",
    )
    write_json(base / "frozen-manifest.json", manifest)
    candidate = dict(
        manifest, version="0.115.294-dev", validation="frozen_not_uploaded"
    )
    write_json(
        root / "artifacts/0.115.294-test/frozen-manifest.json", candidate
    )
    state = accepted_state(root, frozen, manifest)
    write_json(root / ".work-state/firmware-progress.json", state)
    (root / "firmware").mkdir()
    (root / "firmware/ukraine-status-panel.yaml").write_text(
        f'substitutions:\n  firmware_version: "{candidate["version"]}"\n'
    )
    return state, frozen


def accepted_validation_case(root):
    """Recognize the explicit accepted-with-deferred-hardware status."""
    base = root / "artifacts/0.115.295-test"
    frozen = base / "frozen"
    frozen.mkdir(parents=True)
    manifest = dict(
        version="0.115.295-dev",
        validation="hardware_accepted_shelly_sht_deferred_optional",
        source_fingerprint="d" * 64,
        checksums=frozen_files(frozen),
    )
    write_json(base / "frozen-manifest.json", manifest)
    _path, accepted = MODULE.latest_accepted(root)
    assert accepted["version"] == "0.115.295-dev"
    return 1


def installed_candidate_device_case(root, state):
    """Accept evidence for an explicitly installed active candidate."""
    state_path = root / ".work-state/firmware-progress.json"
    candidate = dict(
        version="0.115.294-dev",
        physical_installed_version="0.115.294-dev",
        source_fingerprint="b" * 64,
    )
    write_json(state_path, dict(state, candidate=candidate))
    device = root / "candidate-device.json"
    write_json(device, dict(version="0.115.294-dev"))
    report = MODULE.audit(root, device=device)
    assert report["status"] == "PASS"
    assert report["device_expected_version"] == "0.115.294-dev"
    write_json(device, dict(version="0.115.292-dev"))
    assert MODULE.audit(root, device=device)["status"] == "FAIL"
    write_json(state_path, state)
    return 2


def drift_cases(root, state):
    """Detect stale pointers, including the original .286 error."""
    path = root / ".work-state/firmware-progress.json"
    cases = 0
    for key in (
        "installed_version",
        "installed_device_version",
        "accepted_version",
        "accepted_at",
        "accepted_source_fingerprint",
        "accepted_ota_sha256",
        "hardware_qualification",
        "source_version",
        "production_fingerprint",
        "frozen_image_sha256",
        "frozen_image",
    ):
        bad = dict(state)
        bad[key] = "0.115.286-dev"
        write_json(path, bad)
        assert MODULE.audit(root)["status"] == "FAIL", key
        cases += 1
    write_json(path, state)
    assert MODULE.audit(root, fingerprint="c" * 64)["status"] == "FAIL"
    assert MODULE.audit(root, running_jobs=["UNRECORDED"])["status"] == "FAIL"
    assert (
        MODULE.audit(root, fingerprint="b" * 64, running_jobs=["UART1"])[
            "status"
        ]
        == "PASS"
    )
    return cases + 3


def active_pointer_cases(root, state):
    """Reject stale accepted history and active task/stage mirrors."""
    path = root / ".work-state/firmware-progress.json"
    cases = 0
    mutations = (
        {"latest_hardware_checkpoint": {"version": "0.115.292-dev"}},
        {"accepted_candidates": []},
        {"current_task": "0.115.292-dev accepted"},
        {"current_stage": "REVIEW-292-ACCEPTED"},
    )
    for values in mutations:
        bad = dict(state)
        bad.update(values)
        write_json(path, bad)
        assert MODULE.audit(root)["status"] == "FAIL", values
        cases += 1
    write_json(path, state)
    return cases



def active_task_context_cases(root, state):
    """Allow installed candidates but reject false accepted-release claims."""
    path = root / ".work-state/firmware-progress.json"
    allowed = (
        "Installed 0.115.422-dev; accepted 0.115.293-dev rollback intact",
        "0.115.422-dev on hardware; accepted rollback 0.115.293-dev",
        "0.115.422-dev tested, 0.115.293-dev is accepted",
        "Observed 0.115.422-dev and source 0.115.294-dev only",
        "0.115.422-dev not accepted as a release",
        "not accepted 0.115.292-dev; installed 0.115.422-dev",
        "0.115.292-dev was not accepted, 0.115.293-dev is accepted",
    )
    refused = (
        "0.115.292-dev accepted; observed 0.115.293-dev in diagnostics",
        "accepted 0.115.292-dev; 0.115.293-dev backup also available",
        "accepted rollback 0.115.292-dev; observed 0.115.422-dev",
        "accepted 0.115.293-dev; 0.115.292-dev is accepted",
    )
    for message in allowed:
        write_json(path, dict(state, current_task=message))
        assert MODULE.audit(root)["status"] == "PASS", message
    for message in refused:
        write_json(path, dict(state, current_task=message))
        assert MODULE.audit(root)["status"] == "FAIL", message
    write_json(path, state)
    return len(allowed) + len(refused)



def active_stage_context_cases(root, state):
    """Distinguish stage names discussing acceptance from sealed claims."""
    path = root / ".work-state/firmware-progress.json"
    allowed = (
        "422-SOURCE-ONLY-AUDIT-ACCEPTED-REFERENCE-FIX-IN_PROGRESS",
        "422-AUDIT-ACCEPTED-POINTER-CHECK_IN_PROGRESS",
        "REVIEW-293-ACCEPTED",
    )
    refused = (
        "REVIEW-292-ACCEPTED",
        "RELEASE-292-ACCEPTED-FINAL",
        "RELEASE-292-ACCEPTED-SEALED",
    )
    for stage in allowed:
        write_json(path, dict(state, current_stage=stage))
        assert MODULE.audit(root)["status"] == "PASS", stage
    for stage in refused:
        write_json(path, dict(state, current_stage=stage))
        assert MODULE.audit(root)["status"] == "FAIL", stage
    write_json(path, state)
    return len(allowed) + len(refused)


def candidate_current_cases(root, state, state_path, current):
    """Check CURRENT while source is newer than the accepted baseline."""
    candidate = dict(state, current_task_status="IN_PROGRESS")
    write_json(state_path, candidate)
    message = candidate["current_task"]
    current.write_text(
        f"stage={candidate['current_stage']}\n"
        f"status=IN_PROGRESS\nmessage={message}\n"
    )
    assert MODULE.audit(root)["status"] == "PASS"
    current.write_text(
        f"stage={candidate['current_stage']}\n"
        "status=IN_PROGRESS\nmessage=stale candidate task\n"
    )
    assert MODULE.audit(root)["status"] == "FAIL"
    return 2


def current_file_cases(root, state):
    """Reject stale CURRENT for active candidates and accepted baselines."""
    state_path = root / ".work-state/firmware-progress.json"
    firmware = root / "firmware/ukraine-status-panel.yaml"
    original_firmware = firmware.read_text()
    current = root / ".work-state/CURRENT"
    cases = candidate_current_cases(root, state, state_path, current)
    accepted = dict(state, source_version="0.115.293-dev")
    accepted["current_task_status"] = "PASS"
    write_json(state_path, accepted)
    firmware.write_text(
        original_firmware.replace("0.115.294-dev", "0.115.293-dev")
    )
    message = accepted["current_task"]
    current.write_text(
        f"stage=REVIEW-293-ACCEPTED\nstatus=PASS\nmessage={message}\n"
    )
    assert MODULE.audit(root)["status"] == "PASS"
    current.write_text(
        f"stage=REVIEW-292-ACCEPTED\nstatus=PASS\nmessage={message}\n"
    )
    assert MODULE.audit(root)["status"] == "FAIL"
    current.write_text(
        "stage=REVIEW-293-ACCEPTED\nstatus=PASS\nmessage=stale task\n"
    )
    assert MODULE.audit(root)["status"] == "FAIL"
    current.unlink()
    firmware.write_text(original_firmware)
    write_json(state_path, state)
    return cases + 3


def owner_file_cases(root, state):
    """Check only the active top-level owner, not historical owners."""
    path = root / ".work-state/OWNER.json"
    owner = dict(
        status="ACTIVE_MAINTENANCE_NO_SOURCE_CHANGE",
        current_stage=state["current_stage"],
        stage=state["current_stage"],
        operation_dir="artifacts/current",
        note=state["current_task"],
        previous_owner={"status": "PENDING", "current_stage": "OLD"},
    )
    write_json(path, owner)
    assert MODULE.audit(root)["status"] == "PASS"
    owner["current_stage"] = "STALE-STAGE"
    write_json(path, owner)
    assert MODULE.audit(root)["status"] == "FAIL"
    owner["current_stage"] = state["current_stage"]
    owner["stage"] = "STALE-ALIAS"
    write_json(path, owner)
    assert MODULE.audit(root)["status"] == "FAIL"
    owner["stage"] = state["current_stage"]
    owner["note"] = "stale task"
    write_json(path, owner)
    assert MODULE.audit(root)["status"] == "FAIL"
    owner["note"] = state["current_task"]
    current_dir = root / "artifacts/current"
    current_dir.mkdir(parents=True)
    assert MODULE.owner_operation_issues(root, current_dir) == []
    owner["operation_dir"] = "artifacts/stale"
    write_json(path, owner)
    assert MODULE.owner_operation_issues(root, current_dir)
    owner["status"] = "PENDING"
    write_json(path, owner)
    assert MODULE.audit(root)["status"] == "PASS"
    path.unlink()
    return 6


def operation_cases(root, state):
    """Reject zero-attempt recovery after real evidence exists."""
    directory = root / "artifacts/0.115.294-test"
    logs = (
        ("build", "production-build1.log"),
        ("ota", "ota/ota1.log"),
    )
    for kind, name in logs:
        log = directory / name
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("Recorded attempt")
        (directory / (kind + "-job.txt")).write_text(kind + "1")
    path = root / ".work-state/firmware-progress.json"
    pending = dict(
        state, current_operation={"build_attempts": 0, "ota_attempts": 0}
    )
    write_json(path, pending)
    assert MODULE.audit(root, operation_dir=directory)["status"] == "FAIL"
    pending["current_operation"] = {
        "build_attempts": 1,
        "ota_attempts": 1,
        "build_job": "build1",
        "ota_job": "ota1",
    }
    write_json(path, pending)
    assert MODULE.audit(root, operation_dir=directory)["status"] == "PASS"
    pending["current_operation"]["ota_job"] = "WRONG"
    write_json(path, pending)
    assert MODULE.audit(root, operation_dir=directory)["status"] == "FAIL"
    assert (
        MODULE.audit(root, operation_dir=root / "missing")["status"] == "FAIL"
    )
    write_json(path, state)
    return 4


def isolated_log_cases(root, state):
    """Detect zero counters for each real or historical log name alone."""
    path = root / ".work-state/firmware-progress.json"
    cases = 0
    for index, (kind, name) in enumerate(
        (
            ("build", "production-build.log"),
            ("build", "production-build1.log"),
            ("ota", "ota1.log"),
            ("ota", "ota/ota1.log"),
        )
    ):
        for payload in ("", "Recorded attempt"):
            directory = root / f"artifacts/log-only-{index}-{len(payload)}"
            directory.mkdir()
            log = directory / name
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(payload)
            pending = dict(state, current_operation={kind + "_attempts": 0})
            write_json(path, pending)
            assert (
                MODULE.audit(root, operation_dir=directory)["status"] == "FAIL"
            ), name
            pending["current_operation"][kind + "_attempts"] = 1
            write_json(path, pending)
            assert (
                MODULE.audit(root, operation_dir=directory)["status"] == "PASS"
            ), name
            cases += 2
    write_json(path, state)
    return cases


def historical_physical_link_cases(root, state):
    """Distinguish stale archived device identity from accepted metadata."""
    state_path = root / ".work-state/firmware-progress.json"
    evidence = root / "artifacts/physical-proof.json"
    write_json(evidence, {"physical_version_verified": "0.115.421-dev"})
    altered = dict(
        state,
        physical_device_version_actual="0.115.422-dev",
        physical_device_version_evidence="artifacts/physical-proof.json",
    )
    write_json(state_path, altered)
    report = MODULE.audit(root)
    history = report["historical_physical_observation"]
    assert report["status"] == "PASS"
    assert history["warning"] == "STALE_HISTORICAL_PHYSICAL_EVIDENCE_LINK"
    assert history["fresh_physical_verification"] is False
    write_json(evidence, {"physical_version_verified": "0.115.422-dev"})
    history = MODULE.audit(root)["historical_physical_observation"]
    assert history["evidence_matches_version"] is True
    assert history["warning"] is None
    altered["physical_device_version_evidence"] = "../outside.json"
    write_json(state_path, altered)
    history = MODULE.audit(root)["historical_physical_observation"]
    assert history["warning"] == "UNSAFE_HISTORICAL_PHYSICAL_POINTER"
    altered["physical_device_version_evidence"] = "artifacts/missing.json"
    write_json(state_path, altered)
    history = MODULE.audit(root)["historical_physical_observation"]
    assert history["warning"] == "HISTORICAL_PHYSICAL_EVIDENCE_MISSING"
    write_json(state_path, state)
    return 4


def archived_physical_schema_cases(root, state):
    """Recognize authentic schema aliases and reject contradictory versions."""
    state_path = root / ".work-state/firmware-progress.json"
    evidence = root / "artifacts/physical-schema.json"
    altered = dict(
        state,
        physical_device_version_actual="0.115.422-dev",
        physical_device_version_evidence="artifacts/physical-schema.json",
    )
    write_json(state_path, altered)
    for field in ("version", "actual_device_version",
                  "physical_device_version"):
        write_json(evidence, {field: "0.115.422-dev"})
        history = MODULE.audit(root)["historical_physical_observation"]
        assert history["evidence_matches_version"] is True
    write_json(evidence, {
        "version": "0.115.422-dev",
        "physical_version_verified": "0.115.421-dev",
    })
    history = MODULE.audit(root)["historical_physical_observation"]
    assert history["warning"] == "STALE_HISTORICAL_PHYSICAL_EVIDENCE_LINK"
    write_json(state_path, state)
    return 4


def saved_identity_pointer(root, state, pointer):
    """Load one synthetic saved-identity pointer into the audit fixture."""
    data = dict(state, recent_physical_identity=pointer,
                physical_device_version_actual="0.115.422-dev")
    write_json(root / ".work-state/firmware-progress.json", data)
    report = MODULE.audit(root)
    status = report["recent_saved_physical_identity"]["status"]
    assert report["status"] == (
        "PASS" if status == "MATCHED_SAVED_READBACK" else "FAIL"
    )
    return report["recent_saved_physical_identity"]


def saved_identity_path_cases(root, state, pointer):
    """Reject missing files, traversals and symlinked evidence paths."""
    count = 0
    cases = (
        ("artifacts/missing-readback.json", "UNSAFE_OR_MISSING_EVIDENCE"),
        ("../outside.json", "UNSAFE_OR_MISSING_EVIDENCE"),
        (".", "UNSAFE_OR_MISSING_EVIDENCE"),
        ("/tmp/identity.json", "UNSAFE_OR_MISSING_EVIDENCE"),
        ("firmware/ukraine-status-panel.yaml",
         "UNSAFE_OR_MISSING_EVIDENCE"),
    )
    for reference, expected in cases:
        changed = dict(pointer, evidence=reference)
        report = saved_identity_pointer(root, state, changed)
        assert report["status"] == expected
        count += 1
    link = root / "artifacts/recent-symlink.json"
    link.symlink_to(root / "artifacts/recent-identity.json")
    changed = dict(pointer, evidence="artifacts/recent-symlink.json")
    assert saved_identity_pointer(root, state, changed)["status"] == (
        "UNSAFE_OR_MISSING_EVIDENCE")
    real = root / "artifacts/nested"
    real.mkdir()
    write_json(real / "identity.json", {"version": "0.115.422-dev"})
    alias = root / "artifacts/nested-alias"
    alias.symlink_to(real, target_is_directory=True)
    changed = dict(pointer, evidence="artifacts/nested-alias/identity.json")
    assert saved_identity_pointer(root, state, changed)["status"] == (
        "UNSAFE_OR_MISSING_EVIDENCE")
    return count + 2


def saved_identity_payload_cases(root, state, pointer):
    """Reject altered JSON even when an attacker recomputes its digest."""
    evidence = root / "artifacts/recent-identity.json"
    cases = (
        ({"name": "other", "version": "0.115.422-dev", "build": "built"}, 1),
        ({"name": "ukraine-status-panel", "version": "0.115.421-dev",
          "build": "built"}, 1),
        ({"name": "ukraine-status-panel", "version": "0.115.422-dev",
          "build": ""}, 1),
        ({"name": "ukraine-status-panel", "version": "0.115.422-dev"}, 1),
    )
    for data, _ in cases:
        write_json(evidence, data)
        changed = dict(pointer, sha256=hashlib.sha256(
            evidence.read_bytes()).hexdigest())
        observed = saved_identity_pointer(root, state, changed)
        assert observed["status"] == "IDENTITY_VERSION_OR_BUILD_MISMATCH"
        assert observed["sha256_verified"] is True
    evidence.write_text("{not-json")
    changed = dict(pointer, sha256=hashlib.sha256(
        evidence.read_bytes()).hexdigest())
    assert saved_identity_pointer(root, state, changed)["status"] == (
        "INVALID_EVIDENCE_JSON")
    return len(cases) + 1


def recent_saved_identity_cases(root, state):
    """Exercise saved physical readback separately from frozen acceptance."""
    evidence = root / "artifacts/recent-identity.json"
    write_json(evidence, {"name": "ukraine-status-panel",
                          "version": "0.115.422-dev", "build": "test-build"})
    pointer = {
        "version": "0.115.422-dev",
        "evidence": "artifacts/recent-identity.json",
        "sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
    }
    assert MODULE.audit(root)["recent_saved_physical_identity"][
        "status"] == "NOT_RECORDED"
    found = saved_identity_pointer(root, state, pointer)
    assert found["status"] == "MATCHED_SAVED_READBACK"
    assert found["sha256_verified"] is True
    assert found["live_device_contact"] is False
    mismatch = dict(pointer, sha256="0" * 64)
    assert saved_identity_pointer(root, state, mismatch)["status"] == (
        "HASH_MISMATCH")
    invalid = dict(pointer, sha256="bad-sha")
    assert saved_identity_pointer(root, state, invalid)["status"] == (
        "INVALID_SHA256")
    assert saved_identity_pointer(root, state, [])["status"] == (
        "INVALID_POINTER")
    total = 5 + saved_identity_path_cases(root, state, pointer)
    total += saved_identity_payload_cases(root, state, pointer)
    write_json(root / ".work-state/firmware-progress.json", state)
    return total


def strict_input_cases(root: Path) -> int:
    """Fail closed on ambiguous, special and oversized JSON evidence."""
    path = root / "strict-evidence.json"
    bad = (b'{"x":1,"x":2}', b'{"nested":{"x":1,"x":2}}',
           b'{"x":NaN}', b'{"x":1e999}', b'[]', b'{"x":"\xff"}',
           b'{"x":' + b'[' * 2000 + b'0' + b']' * 2000 + b'}')
    for raw in bad:
        path.write_bytes(raw)
        try:
            MODULE.read_json(path)
        except ValueError:
            continue
        raise AssertionError("Invalid evidence accepted")
    value = {"x": "quoted brackets " + "[" * 300 + '"\\}'}
    path.write_text(json.dumps(value))
    if MODULE.read_json(path) != value:
        raise AssertionError("Valid evidence rejected")
    alias = root / "strict-alias.json"
    alias.symlink_to(path)
    fifo = root / "strict-fifo.json"
    os.mkfifo(fifo)
    for candidate in (alias, fifo, root):
        try:
            MODULE.read_json(candidate)
        except (OSError, ValueError):
            continue
        raise AssertionError("Special evidence input accepted")
    with path.open("wb") as stream:
        stream.truncate(MODULE.MAX_PROGRESS_JSON + 1)
    try:
        MODULE.read_json(path)
    except ValueError:
        return len(bad) + 5
    raise AssertionError("Oversized evidence accepted")


def main():
    """Check drift, corrupt images, version order and read-only behavior."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    assert MODULE.version_key("0.115.100-dev") > MODULE.version_key(
        "0.115.99-dev"
    )
    with TemporaryDirectory(prefix="usp-progress-") as directory:
        root = Path(directory)
        state, frozen = fixture(root)
        before = (root / ".work-state/firmware-progress.json").read_bytes()
        assert MODULE.audit(root)["status"] == "PASS"
        assert (
            root / ".work-state/firmware-progress.json"
        ).read_bytes() == before
        cases = strict_input_cases(root)
        cases += installed_candidate_device_case(root, state)
        cases += drift_cases(root, state) + active_pointer_cases(root, state)
        cases += active_task_context_cases(root, state)
        cases += active_stage_context_cases(root, state)
        cases += current_file_cases(root, state)
        cases += owner_file_cases(root, state) + operation_cases(root, state)
        cases += isolated_log_cases(root, state)
        cases += historical_physical_link_cases(root, state)
        cases += archived_physical_schema_cases(root, state)
        cases += recent_saved_identity_cases(root, state)
        cases += accepted_validation_case(root)
        device = root / "device.json"
        write_json(device, dict(version="0.115.292-dev"))
        assert MODULE.audit(root, device=device)["status"] == "FAIL"
        (frozen / "firmware.ota.bin").write_text("corrupt")
        assert MODULE.audit(root)["status"] == "FAIL"
        (frozen / "firmware.ota.bin").unlink()
        (frozen / "firmware.ota.bin").symlink_to(root / "device.json")
        assert MODULE.audit(root)["status"] == "FAIL"
    logger.info(
        "PROGRESS_STATE_NATIVE=PASS cases={} no panel access", cases + 5
    )


if __name__ == "__main__":
    main()
