#!/usr/bin/env python3
"""Archive an exact application build graph for offline validation."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/r43310-deterministic-web459-20261120"
TREE = ROOT / (
    "firmware/.esphome/.esphome/build/usp-web-repro-preview-0-115-459"
)
NINJA = Path("/root/.cache/esphome/idf/tools/ninja/1.12.1/ninja")
MANIFEST_SHA = "38e66b1a39d320cea348f8261151fdf806ccf1d85e90d670fb9145ac3522bc97"
MAIN_SHA = "cf4c095d4adb892bc9a22f8c192c2fc5eb8b200a9daa482ca031fa90855cef1a"
VERSION = "0.115.459-dev"
FILES = (
    ".ninja_deps", ".ninja_log", "build.ninja", "CMakeFiles/rules.ninja",
    "project_description.json", "compile_commands.json", "CMakeCache.txt",
    "config/sdkconfig.h", "config/sdkconfig.json", "flasher_args.json",
)
HEADER = re.compile(r"(.+): #deps (\d+), deps mtime \d+ \((VALID|STALE)\)")


def select_candidate(version):
    """Select immutable paths and fingerprints for the reviewed build."""
    global BASE, TREE, MANIFEST_SHA, MAIN_SHA, VERSION
    if version == VERSION:
        return
    if VERSION == "0.115.459-dev" and version == "0.115.463-dev":
        BASE = ROOT / "artifacts/review433-visible-outage463-20261122"
        TREE = ROOT / ("firmware/.esphome/.esphome/build/"
                       "usp-visible-outage-preview-0-115-463")
        MANIFEST_SHA = (
            "0cbf868fdef725c853099f2eac7450f9391fb03193d4e906a93d30b861c87bfa"
        )
        MAIN_SHA = (
            "508abd3b9c4ae2d2fcff5c6d436be9f62c5c15c0214a90b697af74a728aa2b9d"
        )
        VERSION = version
        return
    if VERSION != "0.115.459-dev" or version != "0.115.461-dev":
        raise ValueError("Unsupported archive candidate")
    BASE = ROOT / "artifacts/review433-weather-quality461-20261120"
    TREE = ROOT / ("firmware/.esphome/.esphome/build/"
                   "usp-weather-quality-preview-0-115-461")
    MANIFEST_SHA = (
        "144b4d82d28ae516ca6e521e5da7aeaa5a75a25f32be399a3c4591128684e05d"
    )
    MAIN_SHA = (
        "47dd4c8003ce6328589da313a31e071d4fcb6f58d21af55f5baaa6e5add09978"
    )
    VERSION = version


def fingerprint(path):
    """Hash a regular file and refuse changes observed while reading it."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing regular input: {path.name}")
    before = path.stat()
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.stat()
    old = (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
    new = (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
    if new != old:
        raise ValueError(f"Input changed while reading: {path.name}")
    return {"sha256": digest, "bytes": before.st_size}


def verify_live_metadata(frozen, tree):
    """Match every archived Ninja metadata member to the current build."""
    archive = frozen / "graph-metadata.tar.gz"
    expected_names = {".ninja_deps", ".ninja_log", "build.ninja",
                      "CMakeCache.txt", "CMakeFiles/rules.ninja"}
    with tarfile.open(archive, "r:gz") as stream:
        members = stream.getmembers()
        if len(members) != len(expected_names) or {
                item.name for item in members} != expected_names:
            raise ValueError("Frozen graph metadata members changed")
        for member in members:
            if not member.isfile():
                raise ValueError("Non-regular frozen graph metadata")
            with stream.extractfile(member) as content:
                expected = hashlib.file_digest(content, "sha256").hexdigest()
            if fingerprint(tree / "build" / member.name) != {
                    "bytes": member.size, "sha256": expected}:
                raise ValueError("Live graph metadata mismatch: " + member.name)


def verify_frozen():
    """Tie the live build directory to the selected immutable artifacts."""
    frozen = BASE / ("frozen-" + VERSION.split(".")[2].split("-")[0])
    manifest = frozen / "build-evidence.json"
    if fingerprint(manifest)["sha256"] != MANIFEST_SHA:
        raise ValueError("Frozen candidate manifest SHA-256 mismatch")
    data = json.loads(manifest.read_text())
    if data["candidate"] != VERSION:
        raise ValueError("Manifest belongs to a different candidate")
    for name, expected in data["images"].items():
        if fingerprint(frozen / name) != expected:
            raise ValueError(f"Frozen artifact mismatch: {name}")
        if VERSION == "0.115.463-dev" and name == "graph-metadata.tar.gz":
            verify_live_metadata(frozen, TREE)
            continue
        live = (TREE / "src/main.cpp" if
                VERSION == "0.115.463-dev" and name == "generated-main.private.cpp"
                else TREE / "build" / name)
        if fingerprint(live) != expected:
            raise ValueError(f"Build output mismatch: {name}")
    if fingerprint(TREE / "src/main.cpp")["sha256"] != MAIN_SHA:
        raise ValueError("Generated main.cpp SHA-256 mismatch")


def parse_dependencies(data):
    """Require unique outputs and the exact positive edge count per object."""
    result = {}
    target = None
    remaining = 0
    for line in data.splitlines():
        if not line:
            continue
        if line.startswith("    "):
            if target is None or remaining <= 0 or not line.strip():
                raise ValueError("Unexpected dependency line")
            result[target].append(line.strip())
            remaining -= 1
            continue
        marker = HEADER.fullmatch(line)
        if marker is None or remaining:
            raise ValueError("Incomplete or invalid Ninja dependency record")
        target, count, status = marker.groups()
        remaining = int(count)
        if status != "VALID" or remaining <= 0 or target in result:
            raise ValueError("Duplicate, stale, or empty Ninja record")
        result[target] = []
    if remaining or not result:
        raise ValueError("Truncated or empty Ninja dependency output")
    return result


def verify_targets(commands, dependencies, expected_count):
    """Match every recorded object to exactly one frozen compiler command."""
    targets = {item["output"] for item in commands}
    if len(commands) != expected_count or len(targets) != expected_count:
        raise ValueError("Unexpected or duplicate compiler output entries")
    if targets != dependencies.keys():
        raise ValueError("Ninja and compiler output sets differ")


def collect_dependencies():
    """Read Ninja metadata through the non-building deps tool."""
    build = TREE / "build"
    proc = subprocess.run(
        [str(NINJA), "-t", "deps"], cwd=build, capture_output=True,
        text=True, check=True, timeout=45,
    )
    if proc.stderr.strip():
        raise ValueError("Ninja emitted diagnostics while reading dependencies")
    graph = parse_dependencies(proc.stdout)
    commands = json.loads((build / "compile_commands.json").read_text())
    verify_targets(commands, graph, 1629)
    if not all((build / name).is_file() for name in graph):
        raise ValueError("A compiler output object is missing")
    return graph


def index_dependencies(graph):
    """Hash the dependency files visible at capture time."""
    approved = (TREE, Path("/root/.cache/esphome/idf"))
    records = {}
    for name in sorted({item for entry in graph.values() for item in entry}):
        path = ((TREE / "build") / name).resolve(strict=True)
        if not any(path.is_relative_to(base) for base in approved):
            raise ValueError("Dependency lies outside the build and toolchain")
        records[name] = fingerprint(path)
    return records


def archive_files(destination, sources):
    """Archive selected files only, using paths relative to the bundle."""
    with tarfile.open(destination, "x:gz", compresslevel=5) as archive:
        for name, file in sorted(sources.items()):
            archive.add(file, arcname=name, recursive=False)


def check_archive(archive_path, expected):
    """Verify every archive member using reads only, without extracting it."""
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        if len(members) != len(expected):
            raise ValueError("Archive member count mismatch")
        if {item.name for item in members} != set(expected):
            raise ValueError("Archive member names mismatch")
        for item in members:
            if not item.isfile() or item.size != expected[item.name]["bytes"]:
                raise ValueError(f"Unexpected archive member: {item.name}")
            with archive.extractfile(item) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != expected[item.name]["sha256"]:
                raise ValueError(f"Archive member changed: {item.name}")


def make_bundle(stage):
    """Validate inputs before and after creating the post-build snapshot."""
    verify_frozen()
    sources = {f"build/{name}": TREE / "build" / name for name in FILES}
    sources["src/main.cpp"] = TREE / "src/main.cpp"
    inputs = {name: fingerprint(path) for name, path in sources.items()}
    graph = collect_dependencies()
    inventory = stage.parent / "dependency-sha256.json"
    records = index_dependencies(graph)
    inventory.write_text(json.dumps(records, indent=2) + "\n")
    sources[inventory.name] = inventory
    inputs[inventory.name] = fingerprint(inventory)
    archive = stage / "build-graph.tar.gz"
    archive_files(archive, sources)
    check_archive(archive, inputs)
    if inputs != {name: fingerprint(path) for name, path in sources.items()}:
        raise ValueError("Build metadata changed during archive")
    if records != index_dependencies(graph):
        raise ValueError("Dependency inputs changed during archive")
    verify_frozen()
    return {
        "version": VERSION,
        "frozen_manifest_sha256": MANIFEST_SHA,
        "compiler_objects": len(graph),
        "dependency_edges": sum(map(len, graph.values())),
        "unique_dependency_paths": len(records),
        "archive": fingerprint(archive),
        "members": inputs,
        "historical_source_bytes_proven": False,
        "qr423_original_recovered": False,
        "independent_rebuild_performed": False,
        "release_go": False,
        "device_contact": False,
    }


def main():
    """Capture a new archive or verify an existing archive in place."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--candidate", choices=("0.115.459-dev", "0.115.461-dev",
                                "0.115.463-dev"),
                        default="0.115.459-dev")
    args = parser.parse_args()
    select_candidate(args.candidate)
    archive = args.output / "build-graph.tar.gz"
    if args.verify:
        report = json.loads((args.output / "receipt.json").read_text())
        if report["version"] != VERSION or report["frozen_manifest_sha256"] != MANIFEST_SHA:
            raise ValueError("Archive belongs to another candidate")
        if fingerprint(archive) != report["archive"]:
            raise ValueError("Build graph archive checksum mismatch")
        check_archive(archive, report["members"])
        logger.info("Build graph archive verified")
        return
    if args.output.exists() or not args.output.parent.is_dir():
        raise ValueError("Output directory must be new")
    with TemporaryDirectory(prefix=".graph-", dir=args.output.parent) as tmp:
        stage = Path(tmp) / "bundle"
        stage.mkdir(mode=0o700)
        report = make_bundle(stage)
        receipt = stage / "receipt.json"
        receipt.write_text(json.dumps(report, indent=2) + "\n")
        for path in stage.iterdir():
            path.chmod(0o400)
        if args.output.exists():
            raise ValueError("Output directory appeared during capture")
        stage.rename(args.output)
    logger.info(
        "Archived {} compiler objects={}, unique dependency paths={}",
        VERSION, report["compiler_objects"], report["unique_dependency_paths"],
    )


if __name__ == "__main__":
    main()
