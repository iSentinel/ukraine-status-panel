#!/usr/bin/env python3
"""Fail closed if a new full-panel QA build lacks safe disk headroom."""

import argparse
import json
from pathlib import Path
import shutil

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def decide(free_bytes, total_bytes, minimum_gib, minimum_percent):
    """Require absolute AND proportional free space before a build."""
    if total_bytes <= 0 or free_bytes < 0 or free_bytes > total_bytes:
        raise ValueError("Invalid disk space numbers")
    if minimum_gib < 0 or minimum_percent < 0 or minimum_percent > 100:
        raise ValueError("Invalid minimum space thresholds")
    free_percent = 100.0 * free_bytes / total_bytes
    allowed = (free_bytes >= minimum_gib * (1024 ** 3)
               and free_percent >= minimum_percent)
    return {
        "status": "GO" if allowed else "NO_GO_LOW_DISK",
        "free_bytes": free_bytes,
        "total_bytes": total_bytes,
        "free_percent": round(free_percent, 2),
        "minimum_free_gib": minimum_gib,
        "minimum_free_percent": minimum_percent,
        "allowed": allowed,
        "delete_performed": False,
        "build_started": False,
    }


def main():
    """Inspect filesystem only; optionally save non-overwriting evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--minimum-gib", type=float, default=5.0)
    parser.add_argument("--minimum-percent", type=float, default=10.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error("Root must be an existing directory")
    if args.output is not None and (
            args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Output must be new and parent must exist")
    usage = shutil.disk_usage(args.root)
    try:
        verdict = decide(usage.free, usage.total, args.minimum_gib,
                         args.minimum_percent)
    except ValueError as error:
        parser.error(str(error))
    if args.output is not None:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(verdict, stream, indent=2)
            stream.write("\n")
    logger.info("SHELLY_QA_BUILD_STORAGE={} free_percent={}",
                verdict["status"], verdict["free_percent"])
    if not verdict["allowed"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
