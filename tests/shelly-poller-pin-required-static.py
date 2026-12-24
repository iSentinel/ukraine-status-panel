#!/usr/bin/env python3
"""Guard Shelly candidate network traffic behind owner-enrolled identity."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "prototypes/shelly-multimodel/shelly_candidate_poller.h"
CLIENT = (ROOT / "prototypes/shelly-multimodel/esp_component/"
          "usp_shelly_next/shelly_next_client.cpp")
CONFIG = ROOT / "firmware/ukraine-status-panel-shelly-stage-qa.yaml"


def check_poller():
    """Require enrolled ID/MAC before any HTTP and verify each response."""
    source = SOURCE.read_text()
    first_get = source.index('"/rpc/Shelly.GetDeviceInfo"')
    required = ("DevicePin enrolled = {}", "!enrolled_.valid",
                "valid_device_id(enrolled_.id)",
                "canonical_mac(enrolled_.mac).empty()")
    assert all(source.index(item) < first_get for item in required)
    pin_check = source.index("matches_device_pin(enrolled_,")
    voltage_get = source.index("const auto reading = transport.get(")
    assert first_get < pin_check < voltage_get
    assert "enrolled_ = {};" in source
    assert "voltage_.disconnect();" in source


def check_component():
    """Verify QA caller cannot supply or auto-enroll a trusted device pin."""
    client = CLIENT.read_text()
    config = CONFIG.read_text()
    assert "poller.configure(usp_shelly_stage::convert_ui(" in client
    assert "local.ui, local.host_confirmed), local.port);" in client
    assert "set_device_pin" not in client
    assert "enroll_device_pin" not in client
    assert "enabled: false" in config and "host_confirmed: false" in config


def main():
    """Check actual source only; never query devices or create firmware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_poller()
    check_component()
    logger.info("SHELLY_POLLER_PIN_REQUIRED=PASS no_auto_enroll_no_http")


if __name__ == "__main__":
    main()
