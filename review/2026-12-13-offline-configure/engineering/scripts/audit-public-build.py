#!/usr/bin/env python3
"""Scan bounded public artifacts for literal and decoded private values.

Exit 0: scoped scan clean; 1: match; 2: input or execution error.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import os
from pathlib import Path
import stat
import sys

from loguru import logger
import yaml

SECRET_LIMIT = 64 * 1024
ARTIFACT_LIMIT = 32 * 1024 * 1024
MAX_ARTIFACTS = 32
MAX_FIELDS = 128
MAX_TOTAL = 128 * 1024 * 1024
SCALAR_TAGS = {f"tag:yaml.org,2002:{tag}"
               for tag in ("str", "int", "float", "bool", "null")}


def _bounded_read(path: Path, limit: int) -> bytes:
    """Reject nonregular files, final symlinks and changing observations."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("Invalid input file")
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > limit
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Input changed")
        return raw


def _secret_values(raw: bytes) -> dict:
    """Allow only a small flat mapping without aliases or duplicate keys."""
    for token in yaml.scan(raw, Loader=yaml.SafeLoader):
        if isinstance(token, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken)):
            raise ValueError("Aliases are not supported")
    node = yaml.compose(raw, Loader=yaml.SafeLoader)
    if (not isinstance(node, yaml.MappingNode)
            or not 1 <= len(node.value) <= MAX_FIELDS):
        raise ValueError("Expected a nonempty flat mapping")
    names = set()
    for key, value in node.value:
        if (not isinstance(key, yaml.ScalarNode)
                or key.tag != "tag:yaml.org,2002:str"
                or not key.value or key.value in names
                or not isinstance(value, yaml.ScalarNode)
                or value.tag not in SCALAR_TAGS):
            raise ValueError("Invalid secret mapping")
        names.add(key.value)
    return yaml.safe_load(raw)


def secret_needles(path: Path) -> list[tuple[str, bytes]]:
    """Preserve literal/base64 scan rules for supported scalar values."""
    values = _secret_values(_bounded_read(path, SECRET_LIMIT))
    needles: list[tuple[str, bytes]] = []
    for name, value in values.items():
        if value is None:
            continue
        raw = str(value).encode()
        if len(raw) >= 4:
            needles.append((f"{name}:literal", raw))
        try:
            decoded = base64.b64decode(str(value), validate=True)
        except (binascii.Error, ValueError):
            continue
        if len(decoded) >= 16:
            needles.append((f"{name}:base64-decoded", decoded))
    if not needles:
        raise ValueError("No eligible secret needles")
    return needles


def _scan(paths: list[Path], needles: list[tuple[str, bytes]]) -> int:
    """Scan all bounded inputs; return a count, not secret labels or paths."""
    if not 1 <= len(paths) <= MAX_ARTIFACTS:
        raise ValueError("Invalid artifact count")
    total, matches = 0, 0
    for path in paths:
        blob = _bounded_read(path, min(ARTIFACT_LIMIT, MAX_TOTAL - total))
        if not blob:
            raise ValueError("Empty artifact")
        total += len(blob)
        matches += sum(needle in blob for _, needle in needles)
    return matches


def main() -> int:
    """Scan selected artifacts with safe diagnostic output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-secrets", required=True, type=Path)
    parser.add_argument("artifact", nargs="+", type=Path)
    args = parser.parse_args()
    logger.remove()
    logger.add(sys.stderr, diagnose=False, backtrace=False,
               format="{time:YYYY-MM-DDTHH:mm:ss.SSS!UTC}Z | {level} | {message}")
    try:
        needles = secret_needles(args.private_secrets)
        matches = _scan(args.artifact, needles)
    except (OSError, ValueError, yaml.YAMLError, RecursionError, OverflowError):
        logger.error("PUBLIC_CREDENTIAL_AUDIT=INVALID_INPUT")
        return 2
    if matches:
        logger.error("PUBLIC_CREDENTIAL_AUDIT=FAIL matches={}", matches)
        return 1
    print(f"Public credential audit: PASS ({len(args.artifact)} artifacts, "
          f"{len(needles)} needles)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
