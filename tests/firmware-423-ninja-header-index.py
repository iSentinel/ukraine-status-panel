#!/usr/bin/env python3
"""Inspect saved QR423 Ninja header graph without rebuilding or device I/O."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = (ROOT / "firmware/.esphome/.esphome/build/"
        "usp-qr-webui-preview-0-115-423/build")
NINJA = Path("/root/.cache/esphome/idf/tools/ninja/1.12.1/ninja")
INDEX_SHA = "d2305e2b56f032b2b8f94a81b7f5c07f62425d9e045f8369edad8f4973bbe082"
EXPECTED = {"idf_framework": 2094, "generated_tree": 1900,
            "xtensa_toolchain": 283}


def digest(path):
    """Hash saved files without modifying them."""
    h = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def group(path):
    """Classify only the original three Ninja include source domains."""
    value = str(path)
    if "/root/.cache/esphome/idf/frameworks/5.5.6/" in value:
        return "idf_framework"
    if str(BASE.parent / "src") in value or str(BASE) in value:
        return "generated_tree"
    if "/root/.cache/esphome/idf/tools/" in value:
        return "xtensa_toolchain"
    raise ValueError("Unexpected QR423 Ninja dependency path")


def read_index():
    """Read saved Ninja metadata; never issue a build/update command."""
    if not NINJA.is_file():
        raise ValueError("Pinned Ninja utility unavailable")
    index = BASE / ".ninja_deps"
    if digest(index) != INDEX_SHA:
        raise ValueError("Saved QR423 Ninja dependency graph changed")
    args = [str(NINJA), "-C", str(BASE), "-t", "deps"]
    process = subprocess.Popen(args, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    names = set()
    objects = references = 0
    for line in process.stdout:
        if line.startswith("    "):
            names.add(line.strip())
            references += 1
        elif ": #deps" in line:
            objects += 1
    process.stdout.close()
    stderr = process.stderr.read()
    if process.wait(timeout=30) or stderr.strip():
        raise ValueError("Failed to inspect preserved Ninja dependencies")
    return names, objects, references


def inspect():
    """Validate all header paths without treating them as sealed history."""
    names, objects, references = read_index()
    counts = Counter()
    missing = Counter()
    for name in names:
        path = Path(name)
        if not path.is_absolute():
            path = BASE / path
        domain = group(path)
        counts[domain] += 1
        if not path.is_file():
            missing[domain] += 1
    if (objects != 1628 or references != 166120 or len(names) != 4277
            or dict(counts) != EXPECTED or missing):
        raise ValueError("Unexpected preserved Ninja dependency graph")
    return make_report(objects, references, len(names), counts)


def make_report(objects, references, unique, groups):
    """Summarize dependency graph without copying headers or secret values."""
    return {
        "status": "PRESERVED_NINJA_HEADER_INDEX_PASS_HISTORIC_INPUTS_UNSEALED",
        "target_version": "0.115.423-dev",
        "ninja_version": "1.12.1",
        "compiled_objects": objects,
        "dependency_edges": references,
        "unique_header_paths": unique,
        "unique_header_groups": dict(groups),
        "missing_header_paths": 0,
        "ninja_deps_sha256": INDEX_SHA,
        "ninja_log_sha256": digest(BASE / ".ninja_log"),
        "compiler_commands_sha256": digest(BASE / "compile_commands.json"),
        "original_epoch_is_independently_sealed": False,
        "source_contents_at_original_build_cryptographically_proven": False,
        "independent_rebuild_executed": False,
        "formal_release_accepted": False,
        "no_secret_values_or_hashes_saved": True,
        "device_contacted": False, "ota_attempts": 0,
        "uart_openings": 0, "release_pointer_changes": 0,
    }


def main():
    """Produce one exclusive private JSON report with --help support."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = inspect()
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("QR423_NINJA_GRAPH=PASS objects={} edges={} headers={} "
                "sealed=False", report["compiled_objects"],
                report["dependency_edges"], report["unique_header_paths"])


if __name__ == "__main__":
    main()
