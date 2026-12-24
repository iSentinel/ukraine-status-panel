#!/usr/bin/env python3
"""Fail closed if ESP32 full-build workspace has insufficient free disk."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
GIB = 1024 * 1024 * 1024
DEFAULT_REQUIRED_GIB = 6


def evaluate(free_bytes: int, required_bytes: int) -> str:
    """Treat the exact threshold as sufficient, never round free space up."""
    if free_bytes < 0 or required_bytes <= 0:
        raise ValueError("Invalid disk capacity or required threshold")
    return "PASS" if free_bytes >= required_bytes else "BLOCKED_LOW_SPACE"


def inspect(path: Path, required_gib: int) -> dict:
    """Observe one mounted filesystem without deleting or allocating files."""
    if not path.is_dir():
        raise ValueError("Build workspace must be an existing directory")
    if not 1 <= required_gib <= 1024:
        raise ValueError("Required GiB must be between 1 and 1024")
    usage = shutil.disk_usage(path)
    required = required_gib * GIB
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": evaluate(usage.free, required),
        "workspace": str(path.resolve()),
        "filesystem_total_bytes": usage.total,
        "filesystem_used_bytes": usage.used,
        "filesystem_free_bytes": usage.free,
        "minimum_free_gib": required_gib,
        "free_gib": round(usage.free / GIB, 3),
        "read_only": True,
        "deletions": 0,
        "ota_attempts": 0,
    }


def arguments() -> argparse.Namespace:
    """Expose a deterministic noninteractive disk preflight."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=ROOT)
    parser.add_argument("--min-gib", type=int, default=DEFAULT_REQUIRED_GIB)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output is not None and (
            args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Output must be new in an existing directory")
    return args


def main() -> None:
    """Exit nonzero before new Xtensa compilation when headroom is low."""
    args = arguments()
    try:
        result = inspect(args.path, args.min_gib)
    except ValueError as error:
        raise SystemExit("BUILD_HEADROOM=INVALID " + str(error)) from error
    if args.output is not None:
        with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT |
                              os.O_EXCL, 0o600), "w") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    logger.info("BUILD_HEADROOM={} free_gib={} min_gib={} "
                "ota=0 deletions=0", result["status"], result["free_gib"],
                result["minimum_free_gib"])
    if result["status"] != "PASS":
        raise SystemExit(3)


if __name__ == "__main__":
    main()
