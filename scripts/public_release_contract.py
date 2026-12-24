"""Validate public metadata and bind publication to a declared accepted image.

The hardware declaration remains a reviewed repository input. This module
checks its exact image identity; it cannot perform hardware acceptance.
"""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path
import re

MAX_FACTORY_BYTES = 16 * 1024 * 1024


def read_snapshot(path: Path, limit: int) -> str:
    """Read a bounded regular UTF-8 file without following final symlinks."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            raise ValueError("Invalid input size or type")
        with os.fdopen(os.dup(fd), "rb") as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(fd)
        if (len(raw) != before.st_size or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Input changed during read")
    finally:
        os.close(fd)
    return raw.decode("utf-8")


VERSION_PATTERN = r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9][A-Za-z0-9.-]*)?"
VERSION_VALUE = re.compile(
    rf"""(?:"({VERSION_PATTERN})"|'({VERSION_PATTERN})'|({VERSION_PATTERN}))(?:[ ]+#.*)?"""
)


def substitution_version(text: str) -> str:
    """Recognize the canonical initial substitutions block, not full YAML."""
    lines = [line for line in text.splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    if not lines or lines[0] != "substitutions:":
        raise ValueError("Canonical substitutions block required")
    versions = []
    for line in lines[1:]:
        if not line.startswith(" "):
            break
        match = re.fullmatch(r"  ([A-Za-z_][A-Za-z0-9_]*):[ ]*(.*)", line)
        if match is None:
            raise ValueError("Unsupported substitutions syntax")
        key, value = match.groups()
        if key == "firmware_version":
            parsed = VERSION_VALUE.fullmatch(value.strip())
            if parsed is None:
                raise ValueError("Invalid firmware version")
            versions.append(next(item for item in parsed.groups() if item))
    if len(versions) != 1 or len(versions[0]) > 64:
        raise ValueError("One bounded firmware version required")
    for line in lines[1:]:
        if re.match(r"""^(?:substitutions|"substitutions"|'substitutions')[ ]*:""", line):
            raise ValueError("Duplicate substitutions block")
        if line in ("---", "..."):
            raise ValueError("Multiple YAML documents unsupported")
    return versions[0]


def public_yaml_version(path: Path) -> str:
    """Read a bounded public profile and extract its canonical version."""
    return substitution_version(read_snapshot(path, 2 * 1024 * 1024))


def valid_factory_parts(parts: object) -> bool:
    """Require one exact part with an integer zero, never bool or float."""
    if not isinstance(parts, list) or len(parts) != 1:
        return False
    part = parts[0]
    return (isinstance(part, dict)
            and set(part) == {"path", "offset"}
            and part["path"] == "firmware.factory.bin"
            and type(part["offset"]) is int and part["offset"] == 0)


def metadata_errors(manifest: dict, status: dict, version: str) -> list[str]:
    """Check profile, installer and status without hardware access."""
    errors = []
    if manifest.get("name") != "Ukraine Status Panel":
        errors.append("unexpected manifest name")
    if manifest.get("version") != version:
        errors.append("manifest/public firmware version mismatch")
    builds = manifest.get("builds")
    valid_build = (
        isinstance(builds, list)
        and len(builds) == 1
        and isinstance(builds[0], dict)
        and builds[0].get("chipFamily") == "ESP32-S3"
    )
    if not valid_build:
        errors.append("manifest must contain one ESP32-S3 build")
    elif not valid_factory_parts(builds[0].get("parts")):
        errors.append(
            "factory image must be relative firmware.factory.bin at offset 0"
        )
    if type(status.get("schema")) is not int or status.get("schema") != 1:
        errors.append("unsupported release-status schema")
    if status.get("version") != manifest.get("version"):
        errors.append("release-status/manifest version mismatch")
    if type(status.get("public_first_flash_hardware_validated")) is not bool:
        errors.append("release-status hardware flag must be boolean")
    return errors


def image_identity(path: Path) -> tuple[int, str]:
    """Hash a bounded regular image and reject observed concurrent mutation."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode)
                or not 0 < before.st_size <= MAX_FACTORY_BYTES):
            raise ValueError("Invalid factory image type or size")
        size = 0
        digest = hashlib.sha256()
        while chunk := os.read(fd, min(1024 * 1024, MAX_FACTORY_BYTES - size + 1)):
            size += len(chunk)
            if size > MAX_FACTORY_BYTES:
                raise ValueError("Factory image exceeds flash capacity")
            digest.update(chunk)
        after = os.fstat(fd)
        if (size != before.st_size or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Factory image changed during hashing")
        return size, digest.hexdigest()
    finally:
        os.close(fd)


def declaration_errors(manifest: dict, status: dict) -> list[str]:
    """Require a version, profile, hash, size and evidence declaration."""
    errors = []
    if status.get("public_first_flash_hardware_validated") is not True:
        errors.append("public first-flash hardware acceptance is not recorded")
    receipt = status.get("hardware_acceptance")
    if not isinstance(receipt, dict):
        return errors + ["exact-image hardware_acceptance receipt is missing"]
    if receipt.get("profile") != "public-first-flash":
        errors.append("hardware receipt is not for public-first-flash")
    if receipt.get("version") != manifest.get("version"):
        errors.append("hardware receipt/manifest version mismatch")
    wanted = receipt.get("factory_sha256")
    if not isinstance(wanted, str) or not re.fullmatch(
        r"[0-9a-f]{64}", wanted
    ):
        errors.append("hardware receipt needs lowercase factory SHA256")
    size = receipt.get("factory_size")
    if type(size) is not int or not 0 < size <= MAX_FACTORY_BYTES:
        errors.append("hardware receipt needs factory size within flash capacity")
    evidence = receipt.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        errors.append(
            "hardware receipt needs an acceptance evidence reference"
        )
    return errors


def acceptance_errors(
    manifest: dict, status: dict, image: Path | None
) -> list[str]:
    """Reject every factory file except the exact declared accepted bytes."""
    errors = declaration_errors(manifest, status)
    if errors:
        return errors
    if image is None:
        return ["--factory-image is required for hardware publication"]
    receipt = status["hardware_acceptance"]
    actual_size, actual_sha = image_identity(image)
    if actual_size != receipt["factory_size"]:
        errors.append("factory image size differs from accepted image")
    if actual_sha != receipt["factory_sha256"]:
        errors.append("factory image SHA256 differs from accepted image")
    return errors
