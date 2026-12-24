#!/usr/bin/env python3
"""Check that a YAML clean-up did not change what the firmware gets.

ESPHome turns a profile into one final configuration: every !include is
filled in, every variable is replaced and every default is added. If that
final configuration is the same before and after a change, the generated
firmware code is the same too (only line numbers in it can move).

This script takes the old version of a profile from git, puts it next to
the current file (so relative !include paths and assets still work), asks
ESPHome for the final configuration of both and compares them.

Example:
    python3 scripts/compare-profile-config.py \
        --profile firmware/<profile>.yaml --rev HEAD

Exit code 0 means "the same", 1 means "different" (the first lines of the
difference are written to the log).
"""
import argparse
import difflib
import os
from pathlib import Path
import subprocess
import sys

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
# How many lines of the difference to show in the log.
DIFF_LINES = 40


def old_profile_text(profile: Path, revision: str) -> str:
    """Return the profile text as it was in the given git revision."""
    relative = profile.resolve().relative_to(ROOT)
    return subprocess.run(
        ["git", "show", f"{revision}:{relative.as_posix()}"],
        cwd=ROOT, check=True, capture_output=True, text=True).stdout


def final_config(profile: Path) -> list[str]:
    """Ask ESPHome for the final configuration of one profile.

    A fixed hash seed keeps the output order the same between runs.
    Secrets are hidden by ESPHome in this output.
    """
    environment = dict(os.environ, PYTHONHASHSEED="0")
    result = subprocess.run(
        ["esphome", "config", profile.name], cwd=profile.parent,
        env=environment, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("esphome config failed for {}:\n{}", profile.name,
                     result.stderr[-2000:])
        raise SystemExit(2)
    return result.stdout.splitlines()


def compare(profile: Path, revision: str) -> bool:
    """Return True when the old and the current profile match."""
    # The old copy lives next to the current file, so includes still work.
    old_copy = profile.with_name(f".compare-{revision}-{profile.name}")
    old_copy.write_text(old_profile_text(profile, revision))
    try:
        before = final_config(old_copy)
    finally:
        old_copy.unlink()
    after = final_config(profile)
    if before == after:
        return True
    difference = difflib.unified_diff(before, after, "before", "after",
                                      lineterm="")
    for line in list(difference)[:DIFF_LINES]:
        logger.warning(line)
    return False


def main() -> None:
    """Read the options, compare and set the exit code."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--profile", type=Path, required=True,
                        help="profile file to check")
    parser.add_argument("--rev", default="HEAD",
                        help="git revision of the old version "
                             "(default HEAD)")
    args = parser.parse_args()
    if compare(args.profile, args.rev):
        logger.info("PROFILE_CONFIG_SAME profile={} rev={}",
                    args.profile.name, args.rev)
        return
    logger.error("PROFILE_CONFIG_DIFFERENT profile={} rev={}",
                 args.profile.name, args.rev)
    sys.exit(1)


if __name__ == "__main__":
    main()
