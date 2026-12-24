#!/usr/bin/env python3
"""Verify explicit .453 candidate and installed .441 sources without OTA."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / ("artifacts/review433-source-profile453-20261119/"
                  "release-profile453.json")
PROFILE_PIN = "741a40efddd06cdbfc63bc7cb2e2e1b4d16aec0b14edca5fabbaab41bcc3637b"


def digest(path: Path) -> str:
    """Hash a regular file without allocating a large buffer."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing/unsafe source: " + str(path))
    value = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def bound(entry: dict) -> Path:
    """Reject unpinned paths, symlinks and references outside checkout."""
    name = entry["path"]
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Unsafe path in release profile")
    path = ROOT / relative
    if not path.resolve().is_relative_to(ROOT):
        raise ValueError("Source escapes root")
    if digest(path) != entry["sha256"]:
        raise ValueError("Source SHA mismatch: " + name)
    return path


def yaml_fields(path: Path) -> tuple:
    """Require an unambiguous ESPHome version and isolated build path."""
    source = path.read_text()
    versions = re.findall(r'(?m)^\s*firmware_version:\s*"([^"]+)"', source)
    builds = re.findall(r'(?m)^\s*build_path:\s*(\S+)', source)
    if len(versions) != 1 or len(builds) != 1:
        raise ValueError("Unbound YAML version or build path")
    return versions[0], builds[0]


def contract(data: dict) -> None:
    """Forbid release-go, role changes, legacy drift and wrong toolchain."""
    expected = {
        "schema": "usp-explicit-release-profile-v1",
        "candidate_version": "0.115.453-dev",
        "installed_version": "0.115.441-dev",
        "candidate_esphome": "2026.11.0",
        "candidate_lvgl": "9.6.0",
        "candidate_esp_idf": "5.5.6",
        "historical_r433_version_must_remain": "0.115.433-dev",
        "source_role": "PREVIEW_ONLY",
        "physical_release_go": False,
        "owner_hash_specific_approval": False,
        "ota_attempts": 0,
        "test_scope": "SOFTWARE_ONLY_NO_LIVE_DEVICE",
    }
    if any(data.get(key) != value for key, value in expected.items()):
        raise ValueError("Unsafe release profile contract")
    if set(data["roles"]) != {"candidate", "installed"}:
        raise ValueError("Ambiguous firmware roles")
    if len(data["tests"]) != 4:
        raise ValueError("Incomplete targeted source tests")


def check(profile: dict) -> dict:
    """Validate the installed/candidate YAML and original .433 state."""
    contract(profile)
    roles = {key: bound(item) for key, item in profile["roles"].items()}
    if yaml_fields(roles["candidate"]) != (
            "0.115.453-dev", profile["candidate_build_path"]):
        raise ValueError("Candidate YAML belongs to another build")
    if yaml_fields(roles["installed"])[0] != "0.115.441-dev":
        raise ValueError("Physical installed source mismatch")
    historical = ROOT / ".work-state/active-firmware-release.json"
    if digest(historical) != profile["legacy_r433_manifest_sha256"]:
        raise ValueError("Legacy R433 release profile changed")
    if json.loads(historical.read_text())["version"] != "0.115.433-dev":
        raise ValueError("Historical R433 no longer pinned")
    manifest = json.loads(bound(profile["frozen_manifest"]).read_text())
    if (manifest["candidate"] != profile["candidate_version"]
            or manifest["source_pin_count"] != 618
            or manifest["release_go"] is not False):
        raise ValueError("Compiled artifact doesn't match candidate")
    for case in profile["tests"]:
        bound(case)
    return roles


def selected(roles: dict, role: str, requested: Path) -> Path:
    """Require exact config selection rather than silent .415 fallback."""
    if requested.resolve() != roles[role].resolve():
        raise ValueError("Requested YAML is not selected firmware role")
    return roles[role]


def targeted(profile: dict, config: Path) -> list:
    """Run source-pinned host checks with zero live or firmware operations."""
    results = []
    for item in profile["tests"]:
        test = bound(item)
        env = {**os.environ, "USP_CONFIG": str(config),
               "USP_RUN_LIVE": "0", "USP_RUN_BROWSER": "0"}
        result = subprocess.run(
            [sys.executable, str(test)], cwd=ROOT, env=env,
            capture_output=True, timeout=210, check=False)
        results.append({
            "test": item["path"], "exit": result.returncode,
            "output_sha256": sha256(result.stdout + result.stderr).hexdigest(),
        })
        if result.returncode:
            raise ValueError("Pinned test failed: " + item["path"])
    return results


def main() -> None:
    """Produce a scoped receipt without contacting hardware."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "targeted"))
    parser.add_argument("--role", choices=("candidate", "installed"),
                        required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if digest(PROFILE) != PROFILE_PIN:
        parser.error("Frozen profile SHA changed")
    profile = json.loads(PROFILE.read_text())
    config = selected(check(profile), args.role, args.config)
    if args.action == "targeted" and args.role != "candidate":
        parser.error("Targeted .453 checks require candidate role")
    checks = targeted(profile, config) if args.action == "targeted" else []
    receipt = {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "EXACT_ROLE_SHA_PASS_RELEASE_NO_GO",
        "role": args.role, "version": yaml_fields(config)[0],
        "config": str(config.relative_to(ROOT)),
        "config_sha256": digest(config),
        "profile_sha256": PROFILE_PIN, "tests": checks,
        "ota_attempts": 0, "device_reads": 0,
        "release_go": False,
    }
    if args.output is not None:
        if args.output.exists() or not args.output.parent.is_dir():
            parser.error("Output must be new inside an existing directory")
        with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                              os.O_WRONLY, 0o600), "w") as output:
            json.dump(receipt, output, ensure_ascii=False, indent=2)
            output.write("\n")
    logger.info("R43301_PROFILE453=PASS role={} tests={} "
                "release=NO_GO", args.role, len(checks))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
        logger.error("R43301_PROFILE453=FAIL_CLOSED {}", error)
        raise SystemExit(2) from error
