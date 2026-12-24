#!/usr/bin/env python3
"""Check saved firmware progress against local source and frozen evidence.

This tool reads files only. It cannot build, upload, reset or repair state.
Device JSON is earlier read-only evidence, not a new connection to the panel.
"""

import argparse
import hashlib
import json
import math
import os
import stat
from typing import Any
from pathlib import Path
import re

from loguru import logger


ACCEPTED_VALIDATIONS = {
    "hardware_accepted",
    "hardware_accepted_shelly_sht_deferred_optional",
}


MAX_PROGRESS_JSON = 16 * 1024 * 1024
MAX_IDENTITY_JSON = 64 * 1024


def bounded_bytes(path: Path, limit: int) -> bytes:
    """Read one bounded ordinary file, rejecting mutation and final links."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            raise ValueError("Invalid evidence file size or type")
        with os.fdopen(os.dup(fd), "rb") as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(fd)
        if (len(raw) != before.st_size or after.st_size != before.st_size
                or after.st_mtime_ns != before.st_mtime_ns
                or after.st_ctime_ns != before.st_ctime_ns):
            raise ValueError("Evidence changed during read")
        return raw
    finally:
        os.close(fd)


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate JSON keys rather than silently selecting one."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate evidence JSON key")
        result[key] = value
    return result


def reject_constant(_value: str) -> Any:
    """Reject nonstandard numeric constants."""
    raise ValueError("Nonfinite evidence JSON number")


def finite_float(value: str) -> float:
    """Reject overflowing numeric literals."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Nonfinite evidence JSON number")
    return number


def check_nesting(raw: bytes) -> None:
    """Limit container nesting outside escaped JSON strings before parsing."""
    depth = 0
    quoted = False
    escaped = False
    for byte in raw:
        if quoted:
            if escaped:
                escaped = False
            elif byte == 92:
                escaped = True
            elif byte == 34:
                quoted = False
        elif byte == 34:
            quoted = True
        elif byte in (91, 123):
            depth += 1
            if depth > 128:
                raise ValueError("Evidence JSON nesting exceeds limit")
        elif byte in (93, 125):
            depth -= 1
            if depth < 0:
                raise ValueError("Invalid evidence JSON nesting")


def decode_evidence(raw: bytes) -> dict[str, Any]:
    """Require a strict UTF-8 JSON object with finite numbers."""
    check_nesting(raw)
    try:
        value = json.loads(raw.decode("utf-8"),
                           object_pairs_hook=unique_object,
                           parse_constant=reject_constant,
                           parse_float=finite_float)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("Invalid evidence JSON encoding or nesting") from error
    if not isinstance(value, dict):
        raise ValueError("Expected evidence JSON object")
    return value


def read_json(path: Path) -> dict[str, Any]:
    """Read a bounded strict JSON checkpoint or manifest."""
    return decode_evidence(bounded_bytes(path, MAX_PROGRESS_JSON))


def version_key(text: str) -> tuple[int, ...]:
    """Order complete project versions without comparing decimal strings."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)-dev", text)
    if not match:
        raise ValueError(f"Unsupported firmware version: {text}")
    return tuple(int(value) for value in match.groups())


def latest_accepted(root):
    """Select the newest sealed acceptance, ignoring unfinished candidates."""
    records = []
    for path in (root / "artifacts").glob("0.115.*/frozen-manifest.json"):
        value = read_json(path)
        if value.get("validation") in ACCEPTED_VALIDATIONS:
            records.append((version_key(value["version"]), path, value))
    if not records:
        raise ValueError("No hardware-accepted frozen manifest was found")
    _, path, value = max(records, key=lambda row: row[0])
    return path, value


def source_version(root):
    """Read the firmware version without exposing configuration secrets."""
    text = (root / "firmware/ukraine-status-panel.yaml").read_text()
    match = re.search(r'^  firmware_version: "([^"]+)"$', text, re.MULTILINE)
    if not match:
        raise ValueError("Canonical firmware version is missing")
    version_key(match[1])
    return match[1]


def installed_candidate(state, source):
    """Return the active candidate only when state says it is installed."""
    candidate = state.get("candidate")
    if not isinstance(candidate, dict):
        return None
    if candidate.get("version") != source:
        return None
    if candidate.get("physical_installed_version") != source:
        return None
    return candidate


def frozen_issues(path, manifest):
    """Verify sealed files stay inside the frozen directory."""
    issues = []
    frozen = (path.parent / "frozen").resolve()
    names = {
        "firmware.ota.bin",
        "firmware.factory.bin",
        "firmware.elf",
        "sdkconfig",
    }
    checksums = manifest.get("checksums", {})
    if set(checksums) != names:
        return [
            "Accepted manifest has an incomplete or unexpected checksum set"
        ]
    for name, wanted in checksums.items():
        file = (frozen / name).resolve()
        if not file.is_relative_to(frozen):
            issues.append(f"Frozen file leaves the evidence directory: {name}")
            continue
        try:
            with file.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != wanted:
                issues.append(f"Frozen checksum mismatch: {name}")
        except OSError:
            issues.append(f"Frozen file cannot be read: {name}")
    return issues


def hardware_checkpoint_issues(latest, manifest, sha256):
    """Check one mirrored hardware checkpoint object."""
    if latest is not None and not isinstance(latest, dict):
        return ["Checkpoint latest_hardware_checkpoint is not an object"]
    if latest is None:
        return []
    expected = (
        ("version", manifest["version"]),
        ("source_fingerprint", manifest["source_fingerprint"]),
        ("ota_sha256", sha256),
    )
    return [
        f"Latest hardware checkpoint {key} is stale"
        for key, value in expected
        if latest.get(key) != value
    ]


def accepted_pointer_issues(state, manifest):
    """Check mirrored accepted pointers that must track the sealed release."""
    sha256 = manifest["checksums"]["firmware.ota.bin"]
    expected = {
        "accepted_version": manifest["version"],
        "accepted_source_fingerprint": manifest["source_fingerprint"],
        "accepted_ota_sha256": sha256,
        "installed_device_version": manifest["version"],
    }
    if manifest.get("accepted_at"):
        expected["accepted_at"] = manifest["accepted_at"]
    if manifest.get("hardware_qualification_status"):
        expected["hardware_qualification"] = manifest[
            "hardware_qualification_status"
        ]
    issues = [
        f"Checkpoint {key} differs from verified accepted evidence"
        for key, value in expected.items()
        if state.get(key) != value
    ]
    latest = state.get("latest_hardware_checkpoint")
    issues.extend(hardware_checkpoint_issues(latest, manifest, sha256))
    records = state.get("accepted_candidates")
    if records is not None and (
        not isinstance(records, list)
        or not any(
            isinstance(item, dict)
            and item.get("version") == manifest["version"]
            for item in records
        )
    ):
        issues.append("Latest accepted release missing from candidate history")
    return issues



def accepted_task_references(task):
    """Find explicit accepted-version claims, not observed candidates."""
    versions = set()
    patterns = (
        r"\baccepted(?:\s+(?:rollback|release|firmware|image|baseline|"
        r"backup|version))?\s*[:=]?\s*(0\.115\.\d+-dev)\b",
        r"\b(0\.115\.\d+-dev)\s+(?:is\s+)?accepted\b",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, task, re.IGNORECASE):
            preceding = task[max(0, match.start() - 14):match.start()]
            if re.search(r"\b(?:not|never|no)\s*$", preceding,
                         re.IGNORECASE):
                continue
            versions.add(match.group(1))
    return versions


def active_pointer_issues(state, manifest):
    """Reject incorrect accepted-release claims, not installed versions."""
    issues = []
    version = manifest["version"]
    task = state.get("current_task")
    if isinstance(task, str):
        claimed = accepted_task_references(task)
        if any(reference != version for reference in claimed):
            issues.append("Checkpoint current_task claims another accepted release")
    stage = state.get("current_stage")
    if isinstance(stage, str) and re.search(
            r"(?:^|[-_])ACCEPTED(?:[-_](?:FINAL|SEALED))?$",
            stage, re.IGNORECASE):
        patch = version.split(".")[-1].split("-")[0]
        numbers = re.findall(r"(?<!\d)(\d{3})(?!\d)", stage)
        if numbers and patch not in numbers:
            issues.append("Checkpoint stage references older acceptance")
    return issues


def current_file_issues(root, state, _manifest, _source):
    """Check CURRENT always mirrors the active JSON recovery state."""
    path = root / ".work-state/CURRENT"
    if not path.exists():
        return []
    values = {}
    for line in path.read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    expected = {
        "stage": state.get("current_stage"),
        "status": state.get("current_task_status"),
        "message": state.get("current_task"),
    }
    return [
        f"CURRENT {key} differs from firmware-progress.json"
        for key, value in expected.items()
        if value is not None and values.get(key) != value
    ]


def owner_is_active(owner):
    """Recognize both current and historical spellings of running ownership."""
    status = owner.get("status")
    return isinstance(status, str) and (
        status.startswith("ACTIVE") or status in {"IN_PROGRESS", "RUNNING"}
    )


def owner_file_issues(root, state):
    """Reject a stale top-level active recovery-owner stage pointer."""
    path = root / ".work-state/OWNER.json"
    if not path.exists():
        return []
    owner = read_json(path)
    if not owner_is_active(owner):
        return []
    issues = []
    stage = state.get("current_stage")
    if isinstance(stage, str) and owner.get("current_stage") != stage:
        issues.append("OWNER current_stage differs from progress state")
    alias = owner.get("stage")
    if isinstance(alias, str) and isinstance(stage, str) and alias != stage:
        issues.append("OWNER stage differs from progress state")
    task = state.get("current_task")
    if isinstance(task, str) and owner.get("note") != task:
        issues.append("OWNER note differs from firmware-progress.json")
    return issues


def owner_operation_issues(root, directory):
    """Check active recovery ownership points at current operation evidence."""
    if directory is None:
        return []
    path = root / ".work-state/OWNER.json"
    if not path.exists():
        return []
    owner = read_json(path)
    if not owner_is_active(owner):
        return []
    expected = str(directory.resolve().relative_to(root.resolve()))
    if owner.get("operation_dir") != expected:
        return ["OWNER operation_dir differs from supplied operation evidence"]
    return []


def checkpoint_issues(state, manifest, source, manifest_path, root):
    """Compare all authoritative pointers; never rewrite ambiguous state."""
    expected = {
        "installed_version": manifest["version"],
        "source_version": source,
        "production_fingerprint": manifest["source_fingerprint"],
        "frozen_image_sha256": manifest["checksums"]["firmware.ota.bin"],
    }
    issues = [
        f"Checkpoint {key} differs from verified evidence"
        for key, value in expected.items()
        if state.get(key) != value
    ]
    image = state.get("frozen_image", {})
    expected_image = {
        "version": manifest["version"],
        "path": str(
            (manifest_path.parent / "frozen/firmware.ota.bin").relative_to(
                root
            )
        ),
        "sha256": manifest["checksums"]["firmware.ota.bin"],
        "source_fingerprint": manifest["source_fingerprint"],
    }
    if not isinstance(image, dict):
        return issues + ["Checkpoint frozen_image is not an object"]
    issues.extend(
        f"Checkpoint frozen_image.{key} differs from verified evidence"
        for key, value in expected_image.items()
        if image.get(key) != value
    )
    issues.extend(accepted_pointer_issues(state, manifest))
    issues.extend(active_pointer_issues(state, manifest))
    issues.extend(owner_file_issues(root, state))
    return issues


def operation_issues(state, directory):
    """Refuse zero attempts or wrong job pointers after a recorded dispatch."""
    if not directory.is_dir():
        return ["Operation evidence directory does not exist"]
    operation = state.get("current_operation", {})
    if not isinstance(operation, dict):
        return ["Checkpoint current_operation is not an object"]
    issues = []
    logs = (
        ("build", ("production-build.log", "production-build1.log")),
        ("ota", ("ota1.log", "ota/ota1.log")),
    )
    for kind, log_names in logs:
        if any((directory / name).exists() for name in log_names):
            count = operation.get(kind + "_attempts", 0)
            if type(count) is not int or count < 1:
                issues.append(
                    f"Checkpoint {kind}_attempts omits an existing attempt"
                )
    for kind in ("build", "ota", "uart", "hardware"):
        path = directory / (kind + "-job.txt")
        if path.exists():
            job = path.read_text().strip()
            if operation.get(kind + "_job") != job:
                issues.append(
                    f"Checkpoint {kind}_job differs from operation evidence"
                )
    return issues


def supplied_evidence_issues(
    state, device, expected_device, fingerprint, operation_dir
):
    """Check optional saved evidence without contacting physical hardware."""
    issues = []
    if (
        device is not None
        and read_json(device).get("version") != expected_device
    ):
        issues.append(
            "Read-only device evidence differs from expected installed image"
        )
    if (
        fingerprint is not None
        and state.get("source_fingerprint") != fingerprint
    ):
        issues.append(
            "Checkpoint fingerprint differs from supplied source evidence"
        )
    if operation_dir is not None:
        issues.extend(operation_issues(state, operation_dir))
    return issues


def archived_physical_version(evidence):
    """Accept known physical report schemas only when values agree."""
    fields = (
        "physical_version_verified",
        "physical_device_version",
        "actual_device_version",
        "version",
    )
    values = [evidence[name] for name in fields
              if isinstance(evidence.get(name), str)]
    if not values or len(set(values)) != 1:
        return None
    return values[0]


def historical_physical_observation(root, state):
    """Check archived version linkage without calling the physical device."""
    version = state.get("physical_device_version_actual")
    reference = state.get("physical_device_version_evidence")
    result = {
        "last_observed_version": version,
        "evidence_reference": reference,
        "evidence_version": None,
        "evidence_matches_version": None,
        "fresh_physical_verification": False,
        "warning": None,
    }
    if version is None and reference is None:
        return result
    if not isinstance(version, str) or not isinstance(reference, str):
        result["warning"] = "INCOMPLETE_HISTORICAL_PHYSICAL_POINTER"
        return result
    relative = Path(reference)
    if relative.is_absolute() or ".." in relative.parts:
        result["warning"] = "UNSAFE_HISTORICAL_PHYSICAL_POINTER"
        return result
    target = (root / relative).resolve()
    if root not in target.parents or not target.is_file():
        result["warning"] = "HISTORICAL_PHYSICAL_EVIDENCE_MISSING"
        return result
    try:
        evidence = read_json(target)
    except (OSError, ValueError):
        result["warning"] = "HISTORICAL_PHYSICAL_EVIDENCE_INVALID"
        return result
    observed = archived_physical_version(evidence)
    result["evidence_version"] = observed
    result["evidence_matches_version"] = observed == version
    if observed != version:
        result["warning"] = "STALE_HISTORICAL_PHYSICAL_EVIDENCE_LINK"
    return result


def recent_identity_file(root, reference):
    """Return an existing ordinary artifact file, never a linked path."""
    if not isinstance(reference, str) or not reference:
        return None
    relative = Path(reference)
    if (not relative.parts or relative.is_absolute()
            or ".." in relative.parts
            or relative.parts[0] != "artifacts"):
        return None
    if any((root.joinpath(*relative.parts[:index])).is_symlink()
           for index in range(1, len(relative.parts) + 1)):
        return None
    candidate = root / relative
    target = candidate.resolve()
    if (root not in target.parents or not target.is_file()
            or candidate.is_symlink()):
        return None
    return target


def recent_saved_physical_identity(root, state):
    """Check one saved readback without claiming fresh device contact."""
    pointer = state.get("recent_physical_identity")
    result = {
        "status": "NOT_RECORDED", "reference": None,
        "version": None, "sha256_verified": False,
        "live_device_contact": False, "flash_bytes_attested": False,
    }
    if pointer is None:
        return result
    if not isinstance(pointer, dict):
        return dict(result, status="INVALID_POINTER")
    reference = pointer.get("evidence")
    result["reference"] = reference
    result["version"] = pointer.get("version")
    target = recent_identity_file(root, reference)
    if target is None:
        return dict(result, status="UNSAFE_OR_MISSING_EVIDENCE")
    expected = pointer.get("sha256")
    if (not isinstance(expected, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected)):
        return dict(result, status="INVALID_SHA256")
    try:
        raw = bounded_bytes(target, MAX_IDENTITY_JSON)
        identity = decode_evidence(raw)
    except (OSError, ValueError):
        return dict(result, status="INVALID_EVIDENCE_JSON")
    if hashlib.sha256(raw).hexdigest() != expected:
        return dict(result, status="HASH_MISMATCH")
    result["sha256_verified"] = True
    wanted = state.get("physical_device_version_actual")
    valid = (
        isinstance(identity, dict)
        and identity.get("name") == "ukraine-status-panel"
        and isinstance(identity.get("build"), str)
        and bool(identity.get("build").strip())
        and identity.get("version") == pointer.get("version") == wanted
    )
    return dict(result, status="MATCHED_SAVED_READBACK" if valid
                else "IDENTITY_VERSION_OR_BUILD_MISMATCH")


def audit(
    root, device=None, fingerprint=None, running_jobs=(), operation_dir=None
):
    """Return a non-secret source and installed-version report."""
    root = root.resolve()
    state = read_json(root / ".work-state/firmware-progress.json")
    path, accepted = latest_accepted(root)
    source = source_version(root)
    candidate = installed_candidate(state, source)
    expected_device = (candidate or accepted)["version"]
    issues = frozen_issues(path, accepted)
    if not issues:
        issues.extend(checkpoint_issues(state, accepted, source, path, root))
        issues.extend(current_file_issues(root, state, accepted, source))
    issues.extend(
        supplied_evidence_issues(
            state, device, expected_device, fingerprint, operation_dir
        )
    )
    issues.extend(owner_operation_issues(root, operation_dir))
    active = state.get("active_jobs", [])
    issues.extend(
        f"Known running job missing from checkpoint: {job}"
        for job in running_jobs
        if job not in active
    )
    history = historical_physical_observation(root, state)
    recent = recent_saved_physical_identity(root, state)
    if recent["status"] not in ("NOT_RECORDED", "MATCHED_SAVED_READBACK"):
        issues.append("Recent physical readback invalid: " + recent["status"])
    return dict(
        status="PASS" if not issues else "FAIL",
        installed_accepted=accepted["version"],
        source_version=source,
        accepted_manifest=str(path.relative_to(root)),
        installed_candidate=(candidate or {}).get("version"),
        device_expected_version=expected_device,
        issues=issues,
        device_evidence_supplied=device is not None,
        historical_physical_observation=history,
        recent_saved_physical_identity=recent,
        physical_device_contact=False,
        state_modified=False,
    )


def arguments():
    """Describe optional evidence inputs and a new report output path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument(
        "--operation-dir",
        type=Path,
        help="Release evidence directory for attempts and job pointers",
    )
    parser.add_argument(
        "--device-json", type=Path, help="Earlier read-only device snapshot"
    )
    parser.add_argument(
        "--source-fingerprint", help="Expected current source fingerprint"
    )
    parser.add_argument(
        "--running-job",
        action="append",
        default=[],
        help="Job confirmed running through Gateway; repeat as needed",
    )
    parser.add_argument(
        "--output", type=Path, help="New JSON report; overwriting is refused"
    )
    return parser.parse_args()


def main():
    """Exit 2 on inconsistent evidence so continuation cannot silently pass."""
    args = arguments()
    if args.output and args.output.exists():
        raise SystemExit(
            "Report exists; use a new output path to retain evidence"
        )
    try:
        report = audit(
            args.root,
            args.device_json,
            args.source_fingerprint,
            args.running_job,
            args.operation_dir,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error("Progress evidence could not be verified: {}", error)
        raise SystemExit(2) from error
    if args.output:
        with args.output.open("x") as stream:
            stream.write(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n"
            )
    logger.info("PROGRESS_STATE_AUDIT={} {}", report["status"], report)
    raise SystemExit(0 if report["status"] == "PASS" else 2)


if __name__ == "__main__":
    main()
