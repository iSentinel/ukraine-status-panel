#!/usr/bin/env python3
"""Prevent staged Shelly next-source leakage into installed firmware."""

import argparse
import hashlib
from pathlib import Path
import re

from loguru import logger
import yaml


ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "prototypes/shelly-multimodel"
COMPONENT = STAGE / "esp_component/usp_shelly_next"
BASE = ROOT / "firmware/ukraine-status-panel.yaml"
QA = ROOT / "firmware/ukraine-status-panel-shelly-stage-qa.yaml"
MINIMAL = ROOT / "firmware/shelly-next-stage-qa.yaml"
HEADERS = (
    "shelly_rpc_stage.h",
    "shelly_profile_stage.h",
    "shelly_identity_stage.h",
    "shelly_migration_stage.h",
    "shelly_device_pin_stage.h",
    "shelly_recovery_stage.h",
    "shelly_candidate_poller.h",
    "shelly_idf_transport_stage.h",
    "shelly_presentation_stage.h",
    "shelly_shared_snapshot_stage.h",
    "shelly_ui_stage.h",
)


def verify_headers():
    """Require source and generated-local header copies to be identical."""
    for name in HEADERS:
        source = STAGE / name
        staged = COMPONENT / name
        assert source.is_file() and staged.is_file()
        assert hashlib.sha256(source.read_bytes()).digest() == (
            hashlib.sha256(staged.read_bytes()).digest())
    source = ROOT / "firmware/include/usp_mains_header.h"
    staged = COMPONENT / "usp_mains_header.h"
    assert source.read_bytes() == staged.read_bytes()


def verify_isolation():
    """Ensure stable firmware never references or loads stage component."""
    text = BASE.read_text()
    assert not re.search(r"(?m)^usp_shelly_next:", text)
    assert "prototypes/shelly-multimodel/esp_component" not in text
    assert "shelly_next_client.h" not in text
    assert "usp_shelly_em:" in text


def verify_configs():
    """Validate independent project name and locked-off QA mode."""
    for path in (QA, MINIMAL):
        content = path.read_text()
        assert "enabled: false" in content
        assert "host_confirmed: false" in content
        assert "usp_shelly_next:" in content
    config = yaml.safe_load(MINIMAL.read_text())
    options = config["usp_shelly_next"]
    assert options["enabled"] is False
    assert options["host_confirmed"] is False
    assert options["host"] == ""
    qa = QA.read_text()
    assert 'device_name: "usp-panel-shelly-qa"' in qa
    assert "packages:" in qa
    assert "!include ukraine-status-panel.yaml" in qa


def verify_allowlist():
    """Keep staged transport limited to named read-only RPC paths."""
    transport = (STAGE / "shelly_idf_transport_stage.h").read_text()
    assert "disable_auto_redirect = true" in transport
    assert "HTTP_METHOD_GET" in transport
    assert "/rpc/Shelly.GetDeviceInfo" in transport
    assert "/rpc/EM.GetStatus?id=0" in transport
    assert "/rpc/EM1.GetStatus?id=" in transport
    assert "/rpc/Shelly.SetProfile" not in transport


def main():
    """Check future stage isolation without compiling or contacting ESP32."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify_headers()
    verify_isolation()
    verify_configs()
    verify_allowlist()
    logger.info("SHELLY_NEXT_SOURCE_GUARD=PASS headers, QA-only, GET-only")


if __name__ == "__main__":
    main()
