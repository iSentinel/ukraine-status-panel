#!/usr/bin/env python3
"""Preserve OTA/factory images, then remove obsolete ESPHome build workdirs."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
BUILDS = ROOT / "firmware/.esphome/.esphome/build"
PROOF = ROOT / "artifacts/build-cache-clean-20261118"
KEEP = {423, 432, 433, 440, 441, 442, 443, 444, 445, 446, 447}
BINARIES = ("firmware.ota.bin", "firmware.factory.bin")


QA_FILE_SUFFIXES = {".py", ".sh", ".md", ".json"}
PROVENANCE_FILES = (
    "src/main.cpp",
    "dependencies.lock",
    "build/project_description.json",
    "build/compile_commands.json",
    "build/CMakeCache.txt",
    "build/config/sdkconfig.json",
    "build/.ninja_deps",
    "build/.ninja_log",
    "build/build.ninja",
    "build/firmware.elf",
)


def qa_reference_files() -> list[Path]:
    """Collect bounded source-level references, not generated build caches."""
    folders = (ROOT / "tests", ROOT / "scripts",
               ROOT / "docs", ROOT / ".work-state")
    paths = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if (path.is_file() and not path.is_symlink()
                    and path.suffix in QA_FILE_SUFFIXES):
                paths.append(path)
    return paths


def referenced_by_qa(path: Path, sources: list[Path] | None = None) -> bool:
    """Block cleanup of any build named in current QA/docs/state files."""
    for source in qa_reference_files() if sources is None else sources:
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Unsafe QA reference file: {source}")
        if source.stat().st_size > 4 * 1024 * 1024:
            raise ValueError(f"QA reference too large: {source}")
        if path.name in source.read_text(errors="replace"):
            return True
    return False


def escrow_provenance(path: Path) -> dict:
    """Retain exact byte copies of every dependency-graph evidence file."""
    destination = PROOF / "escrow" / path.name / "provenance"
    manifest = {}
    for name in PROVENANCE_FILES:
        source = path / name
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"Provenance file missing or unsafe: {source}")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copy2(source, target)
        if digest(source) != digest(target):
            raise ValueError(f"Provenance escrow hash mismatch: {name}")
        manifest[name] = {"sha256": digest(target),
                          "bytes": target.stat().st_size}
    return manifest


def digest(path: Path) -> str:
    """Hash one file in bounded chunks."""
    value = sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def version(name: str) -> int | None:
    """Accept only precisely named project build directories."""
    if not name.startswith("usp-") or "-0-115-" not in name:
        return None
    suffix = name.rsplit("-0-115-", 1)[1]
    return int(suffix) if suffix.isdigit() else None


def candidate(path: Path) -> bool:
    """Restrict cleanup to old, already built non-production versions."""
    number = version(path.name)
    return (number is not None and number not in KEEP
            and (421 <= number <= 431 or 434 <= number <= 440)
            and path.is_dir() and not path.is_symlink())


def active_compiler() -> bool:
    """Refuse deletion while a firmware build is running."""
    result = subprocess.run(
        ["ps", "-eo", "args"], capture_output=True, text=True, check=True)
    commands = result.stdout.splitlines()
    return any(("esphome compile" in line or "platformio run" in line)
               and "cleanup_obsolete_esphome_builds.py" not in line
               for line in commands)


def scan() -> list[Path]:
    """Return stable, allowlisted build directories only."""
    return sorted(path for path in BUILDS.iterdir() if candidate(path))


def size_bytes(path: Path) -> int:
    """Calculate actual allocated block usage for a directory."""
    result = subprocess.run(
        ["du", "-sB1", str(path)], capture_output=True, text=True,
        check=True)
    return int(result.stdout.split()[0])


def escrow(path: Path) -> dict:
    """Keep only OTA/factory binaries and hashes of their original bytes."""
    destination = PROOF / "escrow" / path.name
    destination.mkdir(parents=True, exist_ok=True)
    result = {}
    for filename in BINARIES:
        original = path / "build" / filename
        if not original.is_file() or original.is_symlink():
            raise ValueError(f"Missing or unsafe binary: {original}")
        copy = destination / filename
        if not copy.exists():
            shutil.copy2(original, copy)
        if digest(original) != digest(copy):
            raise ValueError(f"Escrow hash differs: {filename}")
        result[filename] = {
            "bytes": copy.stat().st_size,
            "sha256": digest(copy),
        }
    elf = path / "build/firmware.elf"
    if elf.is_file():
        result["firmware.elf"] = {
            "bytes_before_cleanup": elf.stat().st_size,
            "sha256_before_cleanup": digest(elf),
            "retained": False,
        }
    return result


def record(path: Path, before: int, retained: dict) -> None:
    """Write audit evidence before removing any intermediate files."""
    destination = PROOF / "records" / f"{path.name}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "timestamp": datetime.now().astimezone().isoformat(),
        "removed_build_dir": str(path.relative_to(ROOT)),
        "allocated_bytes_before": before,
        "retained_images": retained,
        "operation": "remove_rebuildable_build_directory",
    }
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.replace(destination)


def execute(paths: list[Path]) -> None:
    """Delete only directories whose required escrow images verify."""
    if active_compiler():
        raise RuntimeError("Another ESPHome compile is active")
    for path in paths:
        if referenced_by_qa(path):
            raise RuntimeError(f"Build is referenced by QA/docs: {path}")
        before = size_bytes(path)
        provenance = escrow_provenance(path)
        images = escrow(path)
        record(path, before, {"images": images,
                              "provenance": provenance})
        if not candidate(path) or active_compiler():
            raise RuntimeError(f"Safety condition changed: {path}")
        if referenced_by_qa(path):
            raise RuntimeError(f"QA reference appeared: {path}")
        shutil.rmtree(path)
        logger.info("CLEANUP_PASS name={} reclaimed_gib={:.3f}",
                    path.name, before / 1024**3)


def main() -> None:
    """Offer dry-run by default and an explicit idempotent apply."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Archive binary images, then delete old build dirs")
    args = parser.parse_args()
    paths = scan()
    estimated = sum(size_bytes(path) for path in paths)
    logger.info("CLEANUP_DRYRUN candidates={} recoverable_gib={:.2f} "
                "kept_versions={}", len(paths), estimated / 1024**3,
                sorted(KEEP))
    for path in paths:
        logger.info("CANDIDATE {} {:.1f} MiB",
                    path.name, size_bytes(path) / 1024**2)
    if args.apply:
        execute(paths)
        logger.info("CLEANUP_APPLY_PASS candidates={} ota_factory_retained",
                    len(paths))


if __name__ == "__main__":
    main()
