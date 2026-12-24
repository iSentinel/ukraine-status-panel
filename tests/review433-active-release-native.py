#!/usr/bin/env python3
"""Reject old QR415 inputs, changed hashes and mismatched release profiles."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/review433-active-release.py"


def loader():
    """Load the active-release selector without invoking its entrypoint."""
    spec = spec_from_file_location("active_release", SCRIPT)
    tool = module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def rejects(action):
    """Assert an unsafe test input raises an explicit validation error."""
    try:
        action()
    except (ValueError, KeyError):
        return True
    raise AssertionError("An unsafe firmware source passed validation")


def mutations(tool, original):
    """Validate seven source/version/hash failures without changing files."""
    record = tool.load()
    prior = ROOT / "firmware/ukraine-status-panel.yaml"
    assert rejects(lambda: tool.selected_config(record, "source", prior))
    assert rejects(lambda: tool.selected_config(record, "production", prior))
    altered = json.loads(json.dumps(original))
    altered["schema"] = 2
    yield altered
    altered = json.loads(json.dumps(original))
    altered["version"] = "0.115.415-dev"
    yield altered
    altered = json.loads(json.dumps(original))
    altered["source"]["sha256"] = "0" * 64
    yield altered
    altered = json.loads(json.dumps(original))
    altered["production"]["path"] = original["source"]["path"]
    yield altered
    altered = json.loads(json.dumps(original))
    altered["tests"] = altered["tests"][:-1]
    yield altered
    altered = json.loads(json.dumps(original))
    altered["build_path"] = ".esphome/build/legacy-415"
    yield altered
    altered = json.loads(json.dumps(original))
    altered["tests"][0]["test"]["sha256"] = "f" * 64
    yield altered


def test_manifest(tool):
    """Test altered descriptors only inside an isolated temporary folder."""
    original = json.loads(tool.MANIFEST.read_text())
    assert tool.load()["version"] == "0.115.433-dev"
    cases = list(mutations(tool, original))
    with TemporaryDirectory(prefix="r433-active-") as folder:
        target = Path(folder) / "active.json"
        initial = tool.MANIFEST
        try:
            tool.MANIFEST = target
            count = 0
            for case in cases:
                target.write_text(json.dumps(case))
                assert rejects(tool.load)
                count += 1
        finally:
            tool.MANIFEST = initial
    assert count == 7
    return count


def main():
    """Ensure all source guards fail closed without any device access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = loader()
    count = test_manifest(tool)
    logger.info("R433_ACTIVE_RELEASE_NEGATIVE=PASS manifest_cases={} "
                "old_role_rejections=2", count)


if __name__ == "__main__":
    main()
