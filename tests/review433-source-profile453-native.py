#!/usr/bin/env python3
"""Reject cross-version source bindings for the frozen .453 test profile."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/verify-release-profile453.py"
PROFILE = ROOT / ("artifacts/review433-source-profile453-20261119/"
                  "release-profile453.json")


def load():
    """Import the check functions without running the CLI."""
    spec = importlib.util.spec_from_file_location("r433_release453_profile", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def refuse(call) -> int:
    """Require all untrusted candidates to fail closed."""
    try:
        call()
    except (ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Untrusted firmware source passed an exact profile")


def contract_mutations(tool, original: dict) -> int:
    """Reject five release or toolchain substitutions."""
    changes = (
        ("candidate_version", "0.115.415-dev"),
        ("installed_version", "0.115.453-dev"),
        ("candidate_esphome", "2026.10.2"),
        ("physical_release_go", True),
        ("owner_hash_specific_approval", True),
    )
    count = 0
    for name, value in changes:
        fake = deepcopy(original)
        fake[name] = value
        count += refuse(lambda document=fake: tool.check(document))
    return count


def source_mutations(tool, original: dict) -> int:
    """Reject wrong YAML hash, test inventory, build path and old pin."""
    changed = deepcopy(original)
    changed["roles"]["candidate"]["sha256"] = "0" * 64
    count = refuse(lambda: tool.check(changed))
    changed = deepcopy(original)
    changed["legacy_r433_manifest_sha256"] = "0" * 64
    count += refuse(lambda: tool.check(changed))
    changed = deepcopy(original)
    changed["candidate_build_path"] = ".esphome/build/legacy-415"
    count += refuse(lambda: tool.check(changed))
    changed = deepcopy(original)
    changed["tests"] = changed["tests"][:-1]
    count += refuse(lambda: tool.check(changed))
    changed = deepcopy(original)
    changed["tests"][0]["sha256"] = "0" * 64
    count += refuse(lambda: tool.check(changed))
    return count


def role_cases(tool, profile: dict) -> int:
    """Reject implicit legacy selection and wrong installed/candidate roles."""
    roles = tool.check(profile)
    legacy = ROOT / "firmware/ukraine-status-panel.yaml"
    wrong = refuse(lambda: tool.selected(roles, "candidate", legacy))
    wrong += refuse(lambda: tool.selected(
        roles, "installed", roles["candidate"]))
    wrong += refuse(lambda: tool.selected(
        roles, "candidate", roles["installed"]))
    return wrong


def cli_case() -> int:
    """Verify no CLI fallback to historical .415 or wrong active role."""
    command = [sys.executable, str(SCRIPT), "verify", "--role", "candidate",
               "--config", str(ROOT / "firmware/ukraine-status-panel.yaml")]
    result = subprocess.run(command, capture_output=True, timeout=25)
    if result.returncode != 2:
        raise AssertionError("Old .415 source unexpectedly passed CLI")
    return 1


def main() -> None:
    """Assert thirteen negative scenarios and the original exact .453 profile."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = load()
    profile = json.loads(PROFILE.read_text())
    assert tool.digest(PROFILE) == tool.PROFILE_PIN
    count = contract_mutations(tool, profile)
    count += source_mutations(tool, profile)
    count += role_cases(tool, profile)
    count += cli_case()
    assert count == 14, count
    logger.info("R43301_PROFILE453_NATIVE=PASS rejected={} "
                "historical433=unchanged ota=0", count)


if __name__ == "__main__":
    main()
