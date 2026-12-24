#!/usr/bin/env python3
"""Publish a staged local release pair without overwriting existing files."""

import argparse
import os
from pathlib import Path
import re

from loguru import logger


def sync_directory(directory: Path) -> None:
    """Persist directory entries after both links have been created."""
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish_pair(staging: Path, output: Path, name: str) -> str:
    """Return PASS, REFUSED or UNCERTAIN without deleting output files."""
    if not re.fullmatch(r"ukraine-status-panel-[0-9]+\.[0-9]+\.[0-9]+"
                        r"(?:-[A-Za-z0-9][A-Za-z0-9.-]*)?"
                        r"-public-first-flash\.tar\.gz", name):
        return "REFUSED"
    names = (name, name + ".sha256")
    published = False
    try:
        if any(os.path.lexists(output / item) for item in names):
            return "REFUSED"
        for item in names:
            with (staging / item).open("rb") as stream:
                os.fsync(stream.fileno())
        for item in names:
            os.link(staging / item, output / item, follow_symlinks=False)
            published = True
        sync_directory(output)
    except OSError:
        return "UNCERTAIN" if published else "REFUSED"
    return "PASS"


def main() -> int:
    """Publish only the archive pair prepared by the local release builder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staging", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("name")
    args = parser.parse_args()
    result = publish_pair(args.staging, args.output, args.name)
    if result == "UNCERTAIN":
        logger.error("UNCERTAIN release publication; inspect both outputs before retry")
    elif result == "REFUSED":
        logger.error("Release publication refused; existing outputs retained")
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
