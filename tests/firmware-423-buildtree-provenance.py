#!/usr/bin/env python3
"""Verify saved QR423 build-tree provenance without compiling or contacting ESP32."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import stat

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILD_ROOT = (ROOT / "firmware/.esphome/.esphome/build/"
              "usp-qr-webui-preview-0-115-423")
BUILD = BUILD_ROOT / "build"
QA = ROOT / "artifacts/0.115.423-dev-qr-preview-20261113-0312"
FILES = (
    ("build/project_description.json", BUILD / "project_description.json"),
    ("build/compile_commands.json", BUILD / "compile_commands.json"),
    ("build/CMakeCache.txt", BUILD / "CMakeCache.txt"),
    ("build/config/sdkconfig.json", BUILD / "config/sdkconfig.json"),
    ("dependencies.lock", BUILD_ROOT / "dependencies.lock"),
    ("src/main.cpp", BUILD_ROOT / "src/main.cpp"),
    ("build/firmware.ota.bin", BUILD / "firmware.ota.bin"),
    ("build/firmware.factory.bin", BUILD / "firmware.factory.bin"),
    ("build/firmware.elf", BUILD / "firmware.elf"),
)


def digest(path):
    """Hash a regular stable file without following a symbolic link."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Required non-symlink evidence missing: {path.name}")
    initial = path.stat()
    h = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    latest = path.stat()
    if (initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns) != (
            latest.st_dev, latest.st_ino, latest.st_size, latest.st_mtime_ns):
        raise ValueError(f"Evidence changed during hash: {path.name}")
    return {"sha256": h.hexdigest(), "bytes": initial.st_size,
            "mtime_ns": initial.st_mtime_ns}


def parse_json(path):
    """Read fixed local build metadata; never render embedded secrets."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing build metadata")
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Expected build metadata object")
    return result


def check_project(metadata, commands, sdk, lock_text):
    """Validate target, toolchain and pinned component versions."""
    expected = {"project_name": "ukraine-status-panel",
                "target": "esp32s3", "project_version": "2026.10.2",
                "git_revision": "v5.5.6"}
    if any(metadata.get(k) != v for k, v in expected.items()):
        raise ValueError("Build project identity/IDF version mismatch")
    if (sdk.get("IDF_TARGET") != "esp32s3"
            or sdk.get("ESPTOOLPY_FLASHSIZE_16MB") is not True
            or sdk.get("SPIRAM") is not True):
        raise ValueError("Invalid physical ESP32-S3 SDK configuration")
    if not isinstance(commands, list) or len(commands) != 1628:
        raise ValueError("Compile database count changed")
    compiler = Path(shlex.split(commands[0]["command"])[0])
    if not compiler.is_file() or not os.access(compiler, os.X_OK):
        raise ValueError("Pinned Xtensa compiler unavailable")
    if ("/xtensa-esp-elf/bin/" not in str(compiler)
            or "esp-14.2.0_20260121" not in str(compiler)):
        raise ValueError("Pinned toolchain changed")
    for token in ("bblanchon/arduinojson:", "version: 7.4.3",
                  "lvgl/lvgl:", "version: 9.5.0"):
        if token not in lock_text:
            raise ValueError(f"Missing component pin: {token}")
    return str(compiler)


def check_images(fingerprints, manifest):
    """Bind build-tree OTA, factory and ELF to original QA archive."""
    checks = manifest.get("artifacts", {})
    for name in ("firmware.ota.bin", "firmware.factory.bin", "firmware.elf"):
        original = digest(QA / name)
        built = fingerprints["build/" + name]
        if (built["sha256"] != original["sha256"]
                or built["bytes"] != original["bytes"]
                or original["sha256"] != checks[name]["sha256"]
                or original["bytes"] != checks[name]["bytes"]):
            raise ValueError(f"Build-tree image differs: {name}")
    if manifest.get("preview_firmware_version") != "0.115.423-dev":
        raise ValueError("Wrong QA preview version")


def check_sources(manifest, fingerprints):
    """Check pinned source inputs and unsealed sdkconfig continuity."""
    paths = (
        ("source_yaml_sha256", ROOT / "firmware/ukraine-status-panel.yaml"),
        ("build_profile_sha256",
         ROOT / "firmware/ukraine-status-panel-qr-preview-0.115.423-dev.yaml"),
        ("qr_url_helper_sha256", ROOT / "include/usp_webui_qr_url.h"),
    )
    for key, path in paths:
        if digest(path)["sha256"] != manifest.get(key):
            raise ValueError(f"Source changed since QR423 QA build: {key}")
    old = QA / "sdkconfig-buildtree-20261113-unsealed.json"
    if fingerprints["build/config/sdkconfig.json"]["sha256"] != digest(old)["sha256"]:
        raise ValueError("Unsealed SDKCONFIG candidate differs from build tree")


def inspect():
    """Make a SHA-linked advisory, never an accepted release receipt."""
    fingerprints = {name: digest(path) for name, path in FILES}
    manifest = parse_json(QA / "QA-UNSIGNED-MANIFEST.json")
    metadata = parse_json(BUILD / "project_description.json")
    sdk = parse_json(BUILD / "config/sdkconfig.json")
    commands = json.loads((BUILD / "compile_commands.json").read_text())
    lock_text = (BUILD_ROOT / "dependencies.lock").read_text()
    compiler = check_project(metadata, commands, sdk, lock_text)
    check_images(fingerprints, manifest)
    check_sources(manifest, fingerprints)
    return {
        "status": "BUILD_TREE_CONSISTENT_INDEPENDENT_REBUILD_NOT_PERFORMED",
        "firmware": "0.115.423-dev",
        "esp_idf": metadata["git_revision"],
        "esphome": metadata["project_version"],
        "target": metadata["target"],
        "compile_commands": len(commands),
        "toolchain": compiler,
        "original_qa_ota_sha256": manifest["artifacts"]["firmware.ota.bin"]["sha256"],
        "saved_artifacts_identical": ["ota", "factory", "elf"],
        "fingerprints": fingerprints,
        "sdkconfig_is_unsealed": True,
        "source_snapshot_independently_frozen": False,
        "independent_rebuild_executed": False,
        "rebuild_binary_identical": None,
        "formally_release_approved": False,
        "device_contacted": False, "ota_attempts": 0,
        "uart_openings": 0, "release_pointer_changes": 0,
    }


def main():
    """Write an exclusive private report or show --help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = inspect()
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    logger.info("QR423_BUILDTREE_PROVENANCE=PASS independent_rebuild=False "
                "files={} compile_commands={}",
                len(result["fingerprints"]), result["compile_commands"])


if __name__ == "__main__":
    main()
