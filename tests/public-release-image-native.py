#!/usr/bin/env python3
"""Exercise exact-image publication gates with synthetic files only."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.0.0-test"


def fixture(work: Path) -> tuple[dict, Path]:
    """Create test-only metadata, public YAML and dummy image bytes."""
    site = work / "web-installer"
    site.mkdir(parents=True)
    (work / "firmware").mkdir()
    manifest = {
        "name": "Ukraine Status Panel",
        "version": VERSION,
        "builds": [
            {
                "chipFamily": "ESP32-S3",
                "parts": [{"path": "firmware.factory.bin", "offset": 0}],
            }
        ],
    }
    (site / "manifest.json").write_text(json.dumps(manifest))
    for name in ("README.md", "index.html"):
        (site / name).write_text("SYNTHETIC TEST; no hardware acceptance\n")
    (
        work / "firmware/ukraine-status-panel-public-first-flash.yaml"
    ).write_text(f'substitutions:\n  firmware_version: "{VERSION}"\n')
    image = work / "synthetic.factory.bin"
    image.write_bytes(b"\xe9" + bytes(range(256)) * 2)
    status = {
        "schema": 1,
        "version": VERSION,
        "public_first_flash_hardware_validated": True,
        "note": "SYNTHETIC TEST ONLY",
        "hardware_acceptance": {
            "profile": "public-first-flash",
            "version": VERSION,
            "factory_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
            "factory_size": image.stat().st_size,
            "evidence": "synthetic-test-fixture",
        },
    }
    return status, image


def validator(
    work: Path,
    status: dict,
    image: Path | None,
    expected: bool,
    label: str,
    preflight=False,
) -> None:
    """Execute the real CLI and require the intended positive or refusal."""
    site = work / "web-installer"
    (site / "release-status.json").write_text(json.dumps(status))
    command = [
        sys.executable,
        str(ROOT / "scripts/validate-web-manifest.py"),
        "--site-dir",
        str(site),
        "--public-config",
        str(work / "firmware/ukraine-status-panel-public-first-flash.yaml"),
        (
            "--acceptance-preflight"
            if preflight
            else "--require-hardware-validated"
        ),
    ]
    if image is not None:
        command += ["--factory-image", str(image)]
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=20
    )
    (work / (label + ".log")).write_text(result.stdout + result.stderr)
    if (result.returncode == 0) != expected:
        raise AssertionError(
            f"{label}: unexpected gate exit {result.returncode}"
        )


def receipt_mutations(work: Path, accepted: dict, image: Path) -> int:
    """Reject malformed declarations despite a matching hardware flag."""
    mutations = [
        ("missing-receipt", None, None),
        ("wrong-profile", "profile", "production"),
        ("wrong-version", "version", "0.0.1-test"),
        ("missing-hash", "factory_sha256", None),
        ("malformed-hash", "factory_sha256", "x" * 64),
        ("boolean-size", "factory_size", True),
        ("zero-size", "factory_size", 0),
        ("over-flash-size", "factory_size", 16 * 1024 * 1024 + 1),
        ("missing-evidence", "evidence", ""),
    ]
    for label, key, value in mutations:
        status = deepcopy(accepted)
        if key is None:
            status.pop("hardware_acceptance")
        else:
            status["hardware_acceptance"][key] = value
        validator(work, status, image, False, label)
    return len(mutations)


def changed_images(work: Path, accepted: dict, image: Path) -> int:
    """Reject changed bytes even when file size and version match."""
    original = image.read_bytes()
    image.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    validator(work, accepted, image, False, "changed-one-byte")
    image.write_bytes(original[:-1])
    validator(work, accepted, image, False, "truncated")
    image.write_bytes(b"")
    validator(work, accepted, image, False, "empty")
    image.write_bytes(original)
    validator(work, accepted, work / "missing.bin", False, "missing-file")
    return 4


def special_images(work: Path, accepted: dict, image: Path) -> int:
    """Reject unsafe image paths and oversize files with matching declarations."""
    alias = work / "factory-alias.bin"
    alias.symlink_to(image)
    fifo = work / "factory-fifo.bin"
    os.mkfifo(fifo)
    validator(work, accepted, alias, False, "symlink-image")
    validator(work, accepted, fifo, False, "fifo-image")
    validator(work, accepted, work, False, "directory-image")
    large = work / "large.bin"
    with large.open("wb") as stream:
        stream.truncate(16 * 1024 * 1024 + 1)
    validator(work, accepted, large, False, "oversized-image")
    return 4


def bundle_command(work: Path, accepted: dict, image: Path):
    """Prepare copied release scripts and explicit synthetic metadata."""
    scripts = work / "scripts"
    scripts.mkdir()
    for name in (
        "make-public-release.sh",
        "validate-web-manifest.py",
        "public_release_contract.py",
        "public_bundle_publish.py",
    ):
        shutil.copy2(ROOT / "scripts" / name, scripts / name)
    (work / "web-installer/release-status.json").write_text(
        json.dumps(accepted)
    )
    env = dict(os.environ)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    return ["bash", str(scripts / "make-public-release.sh"), str(image)], env


def bundle_existing_outputs(
    work: Path, command: list[str], env: dict[str, str], archive: Path
) -> None:
    """Refuse replacement and protect a preexisting checksum."""
    checksum = archive.with_name(archive.name + ".sha256")
    original_pair = archive.read_bytes(), checksum.read_bytes()
    duplicate = subprocess.run(
        command + [str(work / "approved")], env=env,
        capture_output=True, text=True, timeout=20,
    )
    if duplicate.returncode == 0:
        raise AssertionError("Existing release was accepted for replacement")
    if original_pair != (archive.read_bytes(), checksum.read_bytes()):
        raise AssertionError("Existing release modified")
    conflict = work / "checksum-conflict"
    conflict.mkdir()
    (conflict / checksum.name).write_bytes(b"existing")
    denied = subprocess.run(
        command + [str(conflict)], env=env,
        capture_output=True, text=True, timeout=20,
    )
    if (denied.returncode == 0 or (conflict / archive.name).exists()
            or (conflict / checksum.name).read_bytes() != b"existing"):
        raise AssertionError("Existing checksum was not protected")


def bundle_unsafe_inputs(
    work: Path, command: list[str], env: dict[str, str]
) -> None:
    """Reject an unsafe version or FIFO before creating outputs."""
    site = work / "web-installer"
    manifest = site / "manifest.json"
    original = manifest.read_bytes()
    manifest.write_text(original.decode().replace(VERSION, "../../escaped"))
    denied = subprocess.run(
        command + [str(work / "unsafe")], env=env,
        capture_output=True, text=True, timeout=20,
    )
    manifest.write_bytes(original)
    if denied.returncode == 0 or (work / "unsafe").exists():
        raise AssertionError("Unsafe metadata created output")
    fifo = work / "bundle-input-fifo"
    os.mkfifo(fifo)
    denied = subprocess.run(
        command[:-1] + [str(fifo), str(work / "fifo-output")],
        env=env, capture_output=True, text=True, timeout=20,
    )
    if denied.returncode == 0 or (work / "fifo-output").exists():
        raise AssertionError("FIFO created output")


def bundle(work: Path, accepted: dict, image: Path) -> None:
    """Require the archive to contain the approved copied bytes."""
    command, env = bundle_command(work, accepted, image)
    result = subprocess.run(
        command + [str(work / "approved")],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    (work / "bundle-approved.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise AssertionError("Approved synthetic archive failed")
    archive = next((work / "approved").glob("*.tar.gz"))
    with tarfile.open(archive) as stream:
        name = next(
            n for n in stream.getnames() if n.endswith("/firmware.factory.bin")
        )
        member = stream.extractfile(name)
        if member is None or member.read() != image.read_bytes():
            raise AssertionError("Synthetic archive image mismatch")
    bundle_existing_outputs(work, command, env, archive)
    bundle_unsafe_inputs(work, command, env)
    image.write_bytes(image.read_bytes() + b"changed")
    blocked = subprocess.run(
        command + [str(work / "blocked")],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    (work / "bundle-blocked.log").write_text(blocked.stdout + blocked.stderr)
    if blocked.returncode == 0 or list((work / "blocked").glob("*.tar.gz")):
        raise AssertionError("Changed image unexpectedly bundled")


def metadata_mutations(work: Path, accepted: dict, image: Path) -> int:
    """Reject ambiguous metadata before exact-image admission."""
    path = work / "web-installer/manifest.json"
    original = path.read_bytes()
    text = original.decode()
    inputs = (
        ("duplicate-version", text.replace('"version":', '"version":"x","version":', 1)),
        ("duplicate-offset", text.replace('"offset": 0', '"offset": 1, "offset": 0')),
        ("boolean-offset", text.replace('"offset": 0', '"offset": false')),
        ("float-offset", text.replace('"offset": 0', '"offset": 0.0')),
        ("nan-metadata", text.replace('"offset": 0', '"offset": 0, "x": NaN')),
        ("overflow-metadata", text.replace('"offset": 0', '"offset": 0, "x": 1e999')),
        ("oversized-metadata", text + " " * 65536),
    )
    try:
        for label, value in inputs:
            if value == text:
                raise AssertionError("Mutation did not modify fixture")
            path.write_text(value)
            validator(work, accepted, image, False, label)
        path.unlink()
        target = work / "manifest-copy.json"
        target.write_bytes(original)
        path.symlink_to(target)
        validator(work, accepted, image, False, "symlink-manifest")
    finally:
        if path.is_symlink():
            path.unlink()
        path.write_bytes(original)
    return len(inputs) + 1


def identity_boundaries(work: Path) -> int:
    """Test the exact flash limit and deterministic concurrent mutation."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from public_release_contract import MAX_FACTORY_BYTES, image_identity

    image = work / "boundary.bin"
    with image.open("wb") as stream:
        stream.truncate(MAX_FACTORY_BYTES)
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    if image_identity(image) != (MAX_FACTORY_BYTES, digest):
        raise AssertionError("Exact flash boundary rejected")
    image.write_bytes(b"original")
    original_read = os.read

    def mutate(fd: int, size: int) -> bytes:
        """Change the already open file before the final identity check."""
        chunk = original_read(fd, size)
        if chunk:
            image.write_bytes(b"modified")
        return chunk

    with patch("public_release_contract.os.read", side_effect=mutate):
        try:
            image_identity(image)
        except ValueError:
            pass
        else:
            raise AssertionError("Concurrent image mutation accepted")
    return 2


def version_contract(work: Path, accepted: dict, image: Path) -> int:
    """Require both public CLI tools to agree and reject ambiguous versions."""
    config = work / "firmware/ukraine-status-panel-public-first-flash.yaml"
    original = config.read_text()
    output = work / "generated-manifest.json"
    generator = ROOT / "scripts/generate-web-manifest.py"
    invalid = (
        "substitutions:\n  firmware_version: 0.0.0-test\n  firmware_version: 0.0.0-test\n",
        "other:\n  firmware_version: 0.0.0-test\n",
        "substitutions:\n  firmware_version: ../../unexpected\n",
        "substitutions:\n  firmware_version: !secret version\n",
        "substitutions:\n  firmware_version: 0.0.0-test\n  'firmware_version': 0.0.0-test\n",
        original + "substitutions:\n  firmware_version: 0.0.0-test\n",
        original + "---\nsubstitutions:\n  firmware_version: 0.0.0-test\n",
    )
    try:
        for index, content in enumerate(invalid):
            config.write_text(content)
            validator(work, accepted, image, False, f"version-invalid-{index}")
            result = subprocess.run([sys.executable, str(generator), str(config),
                                     str(output)], capture_output=True, timeout=20)
            if result.returncode == 0 or output.exists():
                raise AssertionError("Invalid version generated a manifest")
    finally:
        config.write_text(original)
    return len(invalid)


def publication_fault(
    work: Path, operation: str, index: int, expected: str, files: int
) -> None:
    """Inject one operation failure while keeping real filesystem outputs."""
    from public_bundle_publish import publish_pair

    staging = work / "stage"
    output = work / "out"
    staging.mkdir(parents=True)
    output.mkdir()
    name = "ukraine-status-panel-0.0.0-test-public-first-flash.tar.gz"
    for item in (name, name + ".sha256"):
        (staging / item).write_bytes(item.encode())
    original = getattr(os, operation)
    calls = 0

    def inject(*args: object, **kwargs: object) -> object:
        """Fail precisely once at the selected filesystem operation."""
        nonlocal calls
        calls += 1
        if calls == index:
            raise OSError("synthetic filesystem failure")
        return original(*args, **kwargs)

    with patch("public_bundle_publish.os." + operation, side_effect=inject):
        result = publish_pair(staging, output, name)
    found = list(output.iterdir())
    if result != expected or len(found) != files or calls < index:
        raise AssertionError(f"Publication failure misclassified: {operation}/{index}")
    for item in found:
        if item.read_bytes() != (staging / item.name).read_bytes():
            raise AssertionError("Published file bytes changed")


def publication_fault_cases(work: Path) -> int:
    """Distinguish pre-publication refusal from partial commit uncertainty."""
    sys.path.insert(0, str(ROOT / "scripts"))
    cases = (
        ("fsync", 1, "REFUSED", 0),
        ("fsync", 2, "REFUSED", 0),
        ("link", 1, "REFUSED", 0),
        ("link", 2, "UNCERTAIN", 1),
        ("fsync", 3, "UNCERTAIN", 2),
    )
    for operation, index, expected, files in cases:
        publication_fault(work / f"fault-{operation}-{index}",
                          operation, index, expected, files)
    return len(cases)


def run(work: Path) -> None:
    """Cover the CLI, declaration preflight and archive construction."""
    work.mkdir(parents=True, exist_ok=False)
    accepted, image = fixture(work)
    validator(work, accepted, image, True, "approved-image")
    validator(work, accepted, None, False, "image-required")
    validator(work, accepted, None, True, "preflight-only", preflight=True)
    unaccepted = deepcopy(accepted)
    unaccepted["public_first_flash_hardware_validated"] = False
    validator(work, unaccepted, image, False, "hardware-false")
    cases = 4 + receipt_mutations(work, accepted, image)
    cases += changed_images(work, accepted, image)
    cases += special_images(work, accepted, image)
    cases += metadata_mutations(work, accepted, image)
    version_cases = version_contract(work, accepted, image)
    bundle(work, accepted, image)
    direct_cases = identity_boundaries(work)
    fault_cases = publication_fault_cases(work)
    (work / "report.json").write_text(
        json.dumps(
            {
                "status": "PASS",
                "cli_cases": cases,
                "bundle_cases": 6,
                "publication_fault_cases": fault_cases,
                "identity_boundary_cases": direct_cases,
                "version_pair_cases": version_cases,
                "synthetic_only": True,
                "device_contact": False,
                "firmware_built": False,
                "publication_attempts": 0,
            },
            indent=2,
        )
        + "\n"
    )
    logger.info("PUBLIC_RELEASE_IMAGE_NATIVE=PASS cli={} bundle=6 identity={}",
                cases, direct_cases)


def main() -> None:
    """Retain evidence only in a new project artifacts directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        output = args.output.resolve()
        if not output.is_relative_to((ROOT / "artifacts").resolve()):
            parser.error("--output must be under project artifacts")
        run(output)
    else:
        with tempfile.TemporaryDirectory(prefix="usp-release-image-") as name:
            run(Path(name) / "check")


if __name__ == "__main__":
    main()
