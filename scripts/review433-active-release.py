#!/usr/bin/env python3
"""Fail-closed selector for active QR433 source, production and tests."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / ".work-state/active-firmware-release.json"
ACTIONS = ("verify", "targeted", "full", "fingerprint")


def hash_file(path):
    """SHA256 a regular local file without following symbolic links."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Not a regular file: {path.name}")
    return sha256(path.read_bytes()).hexdigest()


def local_file(entry):
    """Reject manifest paths outside the checkout and changed source bytes."""
    name = entry["path"]
    path = (ROOT / name).resolve()
    if not path.is_relative_to(ROOT) or Path(name).is_absolute():
        raise ValueError("Manifest path escapes checkout")
    if ".." in Path(name).parts or hash_file(path) != entry["sha256"]:
        raise ValueError(f"Pinned source mismatch: {name}")
    return path


def yaml_fields(path):
    """Extract exactly one version and ESPHome build path from YAML."""
    text = path.read_text()
    version = re.findall(r'(?m)^\s*firmware_version:\s*"([^"]+)"', text)
    build = re.findall(r"(?m)^\s*build_path:\s*(\S+)", text)
    if len(version) != 1 or len(build) != 1:
        raise ValueError(f"Ambiguous version or build path: {path.name}")
    return version[0], build[0]


def load():
    """Require pinned QR433 roles and each independent variant test."""
    record = json.loads(MANIFEST.read_text())
    if record["schema"] != 1 or record["version"] != "0.115.433-dev":
        raise ValueError("Unknown active release schema or version")
    for role in ("source", "production"):
        version, build = yaml_fields(local_file(record[role]))
        if (version, build) != (record["version"], record["build_path"]):
            raise ValueError(f"Active {role} version/build mismatch")
    if [entry["variant"] for entry in record["tests"]] != [
        "QR430", "QR432", "QR433"
    ]:
        raise ValueError("Active variant coverage must be QR430/432/433")
    for entry in record["tests"]:
        config, test = local_file(entry["config"]), local_file(entry["test"])
        if not config.is_file() or not test.is_file():
            raise ValueError("Required test or config missing")
    return record


def selected_config(record, role, requested):
    """Refuse a legacy or another-version source without fallback."""
    selected = local_file(record[role])
    if requested is not None and Path(requested).resolve() != selected:
        raise ValueError(f"Requested {role} is not the active release")
    return selected


def dependency_fingerprint(record):
    """Fingerprint actual current dependency bytes for reproducible QA."""
    digest = sha256()
    count = 0
    for name in record["dependencies"]:
        base = (ROOT / name).resolve()
        if not base.is_relative_to(ROOT) or not base.is_dir():
            raise ValueError(f"Unsafe dependency directory: {name}")
        for path in sorted(base.rglob("*")):
            if "__pycache__" in path.parts or not path.is_file():
                continue
            if path.is_symlink():
                raise ValueError("Dependency contains symbolic link")
            digest.update(str(path.relative_to(ROOT)).encode())
            digest.update(hash_file(path).encode())
            count += 1
    return {"files": count, "sha256": digest.hexdigest()}


def run_checks(record):
    """Run only bound offline QR430, QR432 and QR433 source checks."""
    results = []
    for entry in record["tests"]:
        test_path = local_file(entry["test"])
        started = monotonic()
        process = subprocess.run(
            [sys.executable, str(test_path)], cwd=ROOT,
            capture_output=True, text=True, timeout=210, check=False,
            env={**os.environ, "USP_CONFIG": str(local_file(entry["config"]))},
        )
        results.append({
            "variant": entry["variant"], "test": entry["test"]["path"],
            "test_sha256": entry["test"]["sha256"], "config": entry["config"],
            "exit": process.returncode,
            "elapsed_seconds": round(monotonic() - started, 2),
            "log_sha256": sha256(
                (process.stdout + process.stderr).encode()).hexdigest(),
        })
        if process.returncode:
            raise RuntimeError(f"Targeted test failed: {entry['variant']}")
    return results



def run_full(record, report_path):
    """Run host-only baseline with active QR433 env and exclusive log."""
    if report_path is None:
        raise ValueError("Full regression requires --output")
    log_path = Path(report_path).with_suffix(".private.log").resolve()
    if not log_path.is_relative_to(ROOT / "artifacts"):
        raise ValueError("Full log must be inside artifacts")
    source = local_file(record["source"])
    production = local_file(record["production"])
    environment = {
        **os.environ, "USP_CONFIG": str(source),
        "USP_PRODUCTION_CONFIG": str(production),
        "USP_ACTIVE_RELEASE_ID": record["id"],
        "USP_RUN_LIVE": "0", "USP_RUN_BROWSER": "0",
        "PYTHON_BIN": sys.executable,
    }
    descriptor = os.open(log_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    started = monotonic()
    with os.fdopen(descriptor, "w") as output:
        process = subprocess.run(
            ["bash", str(ROOT / "scripts/run-regression.sh")],
            cwd=ROOT, env=environment, stdout=output,
            stderr=subprocess.STDOUT, timeout=5400, check=False)
        output.flush()
        os.fsync(output.fileno())
    contents = log_path.read_text(errors="replace").splitlines()
    return {
        "exit": process.returncode,
        "positions": sum(line.startswith("==> ") for line in contents),
        "planned_skips": sum("SKIP:" in line for line in contents),
        "last_line": contents[-1] if contents else "EMPTY_LOG",
        "elapsed_seconds": round(monotonic() - started, 2),
        "private_log": str(log_path.relative_to(ROOT)),
        "private_log_sha256": hash_file(log_path),
    }


def record_result(path, result):
    """Write a private receipt exclusively, never clobber earlier runs."""
    target = Path(path).resolve()
    if not target.is_relative_to(ROOT / "artifacts"):
        raise ValueError("Output must be inside project artifacts")
    payload = (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    return sha256(payload).hexdigest()


def main():
    """Resolve explicitly selected firmware and record exact test provenance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--role", choices=("source", "production"),
                        default="source")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    record = load()
    chosen = selected_config(record, args.role, args.config)
    if args.action in ("targeted", "full") and args.config is None:
        parser.error("Running tests requires explicit --config")
    fingerprint_before = dependency_fingerprint(record)
    tests = run_checks(record) if args.action == "targeted" else []
    full = run_full(record, args.output) if args.action == "full" else None
    fingerprint_after = dependency_fingerprint(record)
    if fingerprint_before != fingerprint_after:
        raise RuntimeError("Dependencies changed during active verification")
    result = {
        "status": "PASS" if full is None or (
            full["exit"] == 0 and full["last_line"] == "Regression suite: PASS"
        ) else "FAIL",
        "mode": args.action, "version": record["version"],
        "role": args.role, "chosen_config": str(chosen.relative_to(ROOT)),
        "chosen_sha256": hash_file(chosen),
        "manifest_sha256": hash_file(MANIFEST),
        "dependency_fingerprint": fingerprint_after,
        "tests": tests, "full": full,
        "device_calls": 0, "ota_attempts": 0, "release": "NO_GO",
    }
    proof = record_result(args.output, result) if args.output else "not_saved"
    logger.info("R433_ACTIVE_BINDING={} role={} version={} tests={} proof={}",
                result["status"], args.role, record["version"], len(tests),
                proof)
    if result["status"] != "PASS":
        raise RuntimeError("Active full regression failed; inspect saved log")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        logger.error("R433_ACTIVE_BINDING=FAIL_CLOSED {}", exc)
        raise SystemExit(2) from exc
