#!/usr/bin/env python3
"""Inventory QR423 build input candidates without packaging secrets or building."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/ukraine-status-panel.yaml"
PREVIEW = ROOT / "firmware/ukraine-status-panel-qr-preview-0.115.423-dev.yaml"
BUILD = (ROOT / "firmware/.esphome/.esphome/build/"
         "usp-qr-webui-preview-0-115-423")
COMPONENT_EXT = {".py", ".cpp", ".cc", ".c", ".h", ".hpp", ".json",
                 ".yaml", ".yml", ".html", ".js", ".css", ".script", ".txt"}


def git_paths(*args):
    """Read tracked or modified paths in one invocation, without edits."""
    process = subprocess.run(["git", "-C", str(ROOT), *args],
                             capture_output=True, timeout=40, check=True)
    return set(name.decode("utf-8", "surrogateescape")
               for name in process.stdout.split(b"\0") if name)


def parse_yaml_inputs(text):
    """Identify literal direct header, asset and component references."""
    headers = sorted(set(re.findall(
        r"(?m)^\s*- (include/[a-zA-Z0-9_./-]+\.h)\s*$", text)))
    files = [match.strip().strip("\"'") for match in re.findall(
        r"(?m)^\s*(?:-\s*)?file:\s*(.+?)\s*$", text)]
    local_assets = sorted(set(item for item in files if "://" not in item))
    fonts = sorted(set(item for item in files if item.startswith("gfonts://")))
    rest = text.split("external_components:\n", 1)[1].splitlines()[1:]
    names = []
    for line in rest:
        if line and not line[0].isspace() and not line.startswith("#"):
            break
        matched = re.match(r"^\s{6}- ([a-z][a-z0-9_-]+)\s*$", line)
        if matched:
            names.append(matched.group(1))
    return headers, local_assets, fonts, sorted(set(names))


def candidate_paths(headers, assets, names):
    """Collect direct sources and local component inputs, not build outputs."""
    paths = {SOURCE, PREVIEW}
    paths.update(ROOT / "include" / h.name for h in
                 (ROOT / "include").glob("*.h"))
    paths.update(ROOT / "firmware" / h for h in headers)
    paths.update(ROOT / "firmware" / name for name in assets)
    for name in names:
        folder = ROOT / "components" / name
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError(f"Missing local component directory: {name}")
        for path in folder.rglob("*"):
            if ("__pycache__" not in path.parts and path.is_file()
                    and path.suffix in COMPONENT_EXT):
                paths.add(path)
    return sorted({p.resolve() for p in paths})


def fingerprint(path, tracked, modified, cutoff):
    """Hash one local input and record current Git and modification status."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Unsafe source path: {path}")
    relative = path.relative_to(ROOT).as_posix()
    first = path.stat()
    digest = sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    second = path.stat()
    if (first.st_ino, first.st_size, first.st_mtime_ns) != (
            second.st_ino, second.st_size, second.st_mtime_ns):
        raise ValueError(f"Source changed during inventory: {relative}")
    return {"path": relative, "sha256": digest.hexdigest(),
            "bytes": first.st_size, "mtime_ns": first.st_mtime_ns,
            "git_tracked": relative in tracked,
            "git_modified": relative in modified,
            "mtime_after_saved_build": first.st_mtime_ns > cutoff}


def create_report():
    """Separate current input inventory from historical sealed build proof."""
    text = SOURCE.read_text(encoding="utf-8")
    assert "!include ukraine-status-panel.yaml" in PREVIEW.read_text()
    headers, assets, fonts, components = parse_yaml_inputs(text)
    if not headers or not assets or not components:
        raise ValueError("Could not discover required firmware input groups")
    cutoff = (BUILD / "build/firmware.ota.bin").stat().st_mtime_ns
    tracked = git_paths("ls-files", "-z", "--full-name")
    modified = git_paths("diff", "-z", "--name-only", "HEAD", "--")
    rows = [fingerprint(p, tracked, modified, cutoff)
            for p in candidate_paths(headers, assets, components)]
    if any("secrets.yaml" in x["path"] for x in rows):
        raise ValueError("Secret values must not appear in source manifest")
    return build_report(headers, assets, fonts, components, rows, cutoff)


def build_report(headers, assets, fonts, components, rows, cutoff):
    """Summarize identified sources with explicit provenance limitations."""
    count = lambda key: sum(bool(row[key]) for row in rows)
    return {
        "status": "CURRENT_LOCAL_INPUTS_HASHED_UNSEALED_NOT_REBUILD_COMPLETE",
        "target": "0.115.423-dev", "source_files": rows,
        "source_file_count": len(rows),
        "direct_headers_count": len(headers),
        "local_asset_count": len(assets),
        "external_component_count": len(components),
        "external_component_names": components,
        "external_font_references": fonts,
        "external_fonts_cached_binary_verified": False,
        "firmware_secrets_required": "!secret" in SOURCE.read_text(),
        "private_secrets_values_or_hashes_included": False,
        "source_mtime_reference_build_ns": cutoff,
        "files_newer_than_build": count("mtime_after_saved_build"),
        "untracked_source_files": len(rows) - count("git_tracked"),
        "tracked_modified_source_files": count("git_modified"),
        "component_lock_sha256": sha256(
            (BUILD / "dependencies.lock").read_bytes()).hexdigest(),
        "transitive_cpp_includes_exhaustively_resolved": False,
        "original_build_source_snapshot_sealed": False,
        "current_tree_matches_original_compile_inputs_proven": False,
        "independent_rebuild_executed": False,
        "formal_release_approved": False,
        "device_contacted": False, "ota_attempts": 0,
        "uart_openings": 0, "accepted_pointer_changes": 0,
    }


def check_inventory_shape(report):
    """Reject omitted, substituted, or falsely sealed input categories."""
    headers, assets, fonts, names = parse_yaml_inputs(SOURCE.read_text())
    expected = {p.relative_to(ROOT).as_posix()
                for p in candidate_paths(headers, assets, names)}
    actual = {row.get("path") for row in report["source_files"]}
    if (actual != expected
            or report.get("direct_headers_count") != len(headers)
            or report.get("local_asset_count") != len(assets)
            or report.get("external_component_count") != len(names)
            or report.get("external_component_names") != names
            or report.get("external_font_references") != fonts
            or report.get("firmware_secrets_required") is not True
            or report.get("external_fonts_cached_binary_verified") is not False
            or report.get("transitive_cpp_includes_exhaustively_resolved") is not False
            or report.get("current_tree_matches_original_compile_inputs_proven") is not False):
        raise ValueError("Incomplete source graph or overstated closure")
    rows = report["source_files"]
    if (report.get("untracked_source_files") !=
            sum(not row["git_tracked"] for row in rows)
            or report.get("tracked_modified_source_files") !=
            sum(bool(row["git_modified"]) for row in rows)
            or report.get("files_newer_than_build") !=
            sum(bool(row["mtime_after_saved_build"]) for row in rows)):
        raise ValueError("Source inventory status count mismatch")


def validate_report(report):
    """Fail closed if input hashes, privacy or release boundaries drift."""
    if (report.get("status") !=
            "CURRENT_LOCAL_INPUTS_HASHED_UNSEALED_NOT_REBUILD_COMPLETE"
            or report.get("target") != "0.115.423-dev"
            or report.get("source_file_count") != len(report.get("source_files", []))
            or report.get("direct_headers_count") != 90
            or report.get("local_asset_count") != 119
            or report.get("external_component_count") != 26):
        raise ValueError("Incomplete or changed QR423 source inventory")
    if (report.get("formal_release_approved") is not False
            or report.get("original_build_source_snapshot_sealed") is not False
            or report.get("independent_rebuild_executed") is not False
            or report.get("private_secrets_values_or_hashes_included") is not False):
        raise ValueError("Unsealed source inventory cannot authorize release")
    check_inventory_shape(report)
    seen = set()
    for row in report["source_files"]:
        relative = row.get("path", "")
        path = (ROOT / relative).resolve()
        if (not relative or relative in seen or "secrets.yaml" in relative
                or not path.is_relative_to(ROOT) or not path.is_file()
                or path.is_symlink()):
            raise ValueError("Unsafe source input path")
        seen.add(relative)
        actual = sha256(path.read_bytes()).hexdigest()
        if (actual != row.get("sha256")
                or path.stat().st_size != row.get("bytes")):
            raise ValueError(f"Source hash/size mismatch: {relative}")
    qa = json.loads((ROOT / "artifacts/0.115.423-dev-qr-preview-20261113-0312/"
                     "QA-UNSIGNED-MANIFEST.json").read_text())
    for key, filename in (("source_yaml_sha256",
                           "firmware/ukraine-status-panel.yaml"),
                          ("build_profile_sha256",
                           "firmware/ukraine-status-panel-qr-preview-0.115.423-dev.yaml"),
                          ("qr_url_helper_sha256", "include/usp_webui_qr_url.h")):
        if sha256((ROOT / filename).read_bytes()).hexdigest() != qa[key]:
            raise ValueError("Original QR423 source pin changed")
    return len(seen)


def main():
    """Write a private exclusive JSON report or show --help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = create_report()
    validate_report(result)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("QR423_INPUT_CLOSURE=PASS count={} "
                "untracked={} changed={} newer_than_build={} no_build=True",
                result["source_file_count"], result["untracked_source_files"],
                result["tracked_modified_source_files"],
                result["files_newer_than_build"])


if __name__ == "__main__":
    main()
