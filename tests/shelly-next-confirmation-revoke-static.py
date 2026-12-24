#!/usr/bin/env python3
"""Guard future Shelly config edits against reusing old device consent."""

import argparse
from pathlib import Path
import re

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / "prototypes/shelly-multimodel/esp_component/"
         "usp_shelly_next/shelly_next_client.cpp")
QA = ROOT / "firmware/ukraine-status-panel-shelly-stage-qa.yaml"
CONTROLS = ROOT / "prototypes/shelly-multimodel/shelly_web_controls.qa.yaml"


def method_body(source, method):
    """Extract only the complete setter body from the actual C++ source."""
    pattern = (r"void ShellyNextClient::" + re.escape(method) +
               r"\([^)]*\)\s*\{([^{}]*)\}")
    match = re.search(pattern, source)
    if match is None:
        raise AssertionError(f"Missing or changed {method} contract")
    return match.group(1)


def validate_mutators():
    """Every identity-affecting update must revoke approval and voltage."""
    source = STAGE.read_text()
    for field in ("model", "profile", "host", "channel", "phase"):
        body = method_body(source, f"set_{field}")
        updated = body.index(f"config_.ui.{field} = value;")
        revoked = body.index("config_.host_confirmed = false;")
        stale = body.index("shared_.invalidate();")
        assert updated < revoked < stale, field
        assert "std::lock_guard<std::mutex>" in body
    for field in ("port", "password"):
        body = method_body(source, f"set_{field}")
        assert (body.index(f"config_.{field} = value;") <
                body.index("config_.host_confirmed = false;") <
                body.index("shared_.invalidate();"))
        assert "std::lock_guard<std::mutex>" in body
    for field in ("enabled", "host_confirmed"):
        body = method_body(source, f"set_{field}")
        assert "shared_.invalidate();" in body
        assert "std::lock_guard<std::mutex>" in body


def validate_qa_off():
    """QA mode must not expose device approval or start an HTTP worker."""
    config = QA.read_text()
    controls = CONTROLS.read_text()
    assert "enabled: false" in config
    assert "host_confirmed: false" in config
    assert "set_enabled" not in controls
    assert "set_host_confirmed" not in controls


def main():
    """Run offline source-contract checks without hardware access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    validate_mutators()
    validate_qa_off()
    logger.info("SHELLY_NEXT_CONFIRMATION_REVOKE=PASS mutators=9 no_device")


if __name__ == "__main__":
    main()
