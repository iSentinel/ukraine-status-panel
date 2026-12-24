#!/usr/bin/env python3
"""Verify Shelly host migration preview without device or settings access."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger
import yaml


ROOT = Path(__file__).resolve().parents[1]
IMPORT = ROOT / "tests/shelly-web-import-stage.py"
CONTROLS = ROOT / "prototypes/shelly-multimodel/shelly_web_controls.qa.yaml"
QA_CONFIG = ROOT / "firmware/ukraine-status-panel-shelly-stage-qa.yaml"


def legacy_backup():
    """Produce a synthetic legacy backup with no real credentials."""
    return {"schema": "usp-safe-config-v1", "settings": {
        "shelly": {"host": "192.0.2.18", "port": 80,
                   "channel": "Channel 0", "enabled": "ON"}}}


def check_import(directory):
    """Exercise the CLI and inspect the inert migration plan."""
    original = directory / "legacy.json"
    output = directory / "preview.json"
    original.write_text(json.dumps(legacy_backup()))
    args = [sys.executable, str(IMPORT), "--input", str(original),
            "--output", str(output), "--previous-default-host",
            "192.0.2.19"]
    completed = subprocess.run(args, cwd=ROOT, check=True,
                               capture_output=True, text=True, timeout=30)
    assert "SHELLY_WEB_IMPORT_STAGE=PASS" in completed.stderr
    plan = json.loads(output.read_text())
    assert plan["host"] == "192.0.2.18" and plan["port"] == 80
    assert plan["host_mismatch_notice"] == (
        "SAVED_HOST_DIFFERS_FROM_OLD_DEFAULT")
    assert not plan["enabled"] and not plan["settings_applied"]
    assert not plan["device_contacted"] and not plan["network_auto_discovery"]
    assert plan["model"] == "Unconfigured"
    second = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=30)
    assert second.returncode != 0


def check_staged_web():
    """Ensure QA Web controls cannot approve a migrated connection."""
    controls = yaml.safe_load(CONTROLS.read_text())
    config = QA_CONFIG.read_text()
    assert "enabled: false" in config and "host_confirmed: false" in config
    text = CONTROLS.read_text()
    assert "set_enabled" not in text and "set_host_confirmed" not in text
    assert len(controls["select"]) == 4
    assert controls["text"][0]["id"] == "qa_shelly_host"
    assert controls["text"][0]["initial_value"] == ""


def main():
    """Protect legacy import and user approval contracts."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-shelly-host-drift-") as directory:
        check_import(Path(directory))
    check_staged_web()
    logger.info("SHELLY_HOST_MIGRATION_CONTRACT=PASS no_auto_connect")


if __name__ == "__main__":
    main()
