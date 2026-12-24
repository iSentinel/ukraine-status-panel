#!/usr/bin/env python3
"""Audit saved QR423 compile-source origins without compiling firmware."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILD = (ROOT / "firmware/.esphome/.esphome/build/"
         "usp-qr-webui-preview-0-115-423")
DB = BUILD / "build/compile_commands.json"
INVENTORY = (ROOT / "artifacts/0.115.423-dev-qr-preview-20261113-0312/"
             "qr423-current-source-input-inventory-unsealed.json")
CATEGORIES = {"idf_framework": 815, "managed_components": 639,
              "generated_buildtree": 174}


def digest(path):
    """Read SHA256 for one real input without changing it."""
    h = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def categorize(path):
    """Assign saved compiler paths to disjoint expected source domains."""
    name = str(path)
    if "/root/.cache/esphome/idf/frameworks/5.5.6/" in name:
        return "idf_framework"
    if "/managed_components/" in name:
        return "managed_components"
    if str(BUILD / "src/") in name or str(BUILD / "build/") in name:
        return "generated_buildtree"
    raise ValueError("Unrecognized QR423 compiler source domain")


def local_original(path):
    """Resolve generated local ESPHome component code to repo candidate."""
    try:
        relative = path.relative_to(BUILD / "src")
    except ValueError:
        return None
    if relative.parts[:2] != ("esphome", "components"):
        return None
    candidate = ROOT / "components" / Path(*relative.parts[2:])
    return candidate if candidate.is_file() else None


def inspect(historical_root=None):
    """Validate all 1628 source paths and direct local component copies."""
    commands = json.loads(DB.read_text(encoding="utf-8"))
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    saved = json.loads((INVENTORY.parent
                        / "qr423-buildtree-provenance-first.json").read_text())
    expected = saved["fingerprints"]["build/compile_commands.json"]["sha256"]
    if digest(DB) != expected:
        raise ValueError("Saved QR423 compile database changed since QA")
    if len(commands) != 1628:
        raise ValueError("Saved compile source command count changed")
    counts = Counter()
    local = []
    for entry in commands:
        path = Path(entry["file"])
        if not path.is_file():
            raise ValueError("Compiler input disappeared: " + path.name)
        counts[categorize(path)] += 1
        origin = local_original(path)
        if origin is not None:
            local.append((path, origin))
    if dict(counts) != CATEGORIES or len(local) != 59:
        raise ValueError("Compiler source groups or local source count changed")
    return finish_report(counts, local, inventory, historical_root)


def finish_report(counts, local, inventory, historical_root=None):
    """Pin relevant comparisons; do not mistake them for a rebuild."""
    indexed = {row["path"]: row["sha256"]
               for row in inventory["source_files"]}
    modules = set()
    for generated, original in local:
        relative = original.relative_to(ROOT).as_posix()
        reference = historical_root / relative if historical_root else original
        if not reference.is_file():
            reference = original
        if relative not in indexed or digest(reference) != indexed[relative]:
            raise ValueError("Local counterpart absent from source manifest")
        if digest(generated) != digest(reference):
            raise ValueError("Generated code differs from local source")
        modules.add(original.relative_to(ROOT).parts[1])
    if len(modules) != 26:
        raise ValueError("Not all custom component names were represented")
    depfiles = list((BUILD / "build").rglob("*.d"))
    if depfiles:
        raise ValueError("Expected saved build without GCC depfiles")
    return {
        "status": "COMPILE_INPUT_DIRECT_SOURCE_MATCH_TRANSITIVE_DEPS_UNSEALED",
        "target": "0.115.423-dev",
        "compile_command_count": 1628,
        "compile_database_sha256": digest(DB),
        "source_inventory_sha256": digest(INVENTORY),
        "historical_reference_used": historical_root is not None,
        "source_groups": dict(counts),
        "all_compiler_source_paths_exist": True,
        "generated_local_cpp_direct_matches": len(local),
        "generated_local_cpp_direct_mismatches": 0,
        "covered_local_components": len(modules),
        "gcc_depfiles_count": 0,
        "transitive_header_inputs_proven_complete": False,
        "generated_source_epoch_sealed": False,
        "independent_rebuild_executed": False,
        "release_approved": False,
        "device_contacted": False, "ota_attempts": 0,
        "uart_openings": 0, "release_pointer_changes": 0,
    }


def main():
    """Create exclusive private evidence with familiar --help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = inspect()
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("QR423_COMPILE_SOURCE_GRAPH=PASS files={} "
                "local_equal={} transitive_unsealed=True",
                report["compile_command_count"],
                report["generated_local_cpp_direct_matches"])


if __name__ == "__main__":
    main()
