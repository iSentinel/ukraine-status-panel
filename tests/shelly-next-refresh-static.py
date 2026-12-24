#!/usr/bin/env python3
"""Guard staged Shelly worker polling interval against data races."""

import argparse
from pathlib import Path
import re

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = (ROOT / "prototypes/shelly-multimodel/esp_component/"
             "usp_shelly_next")


def validate():
    """Require an atomic poll interval and safe 1–300 second bounds."""
    header = (COMPONENT / "shelly_next_client.h").read_text()
    source = (COMPONENT / "shelly_next_client.cpp").read_text()
    assert "std::atomic<uint32_t> refresh_ms_{10000}" in header
    assert "std::clamp(value, uint32_t{1000}, uint32_t{300000})" in source
    assert "refresh_ms_.store(bounded, std::memory_order_relaxed)" in source
    assert "refresh_ms_.load(std::memory_order_relaxed)" in source
    assert "vTaskDelay(pdMS_TO_TICKS(delay_ms))" in source
    assert not re.search(r"refresh_ms_\s*=\s*value\s*;", source)
    assert not re.search(r"pdMS_TO_TICKS\(refresh_ms_\)", source)
    assert "SHELLY_NOT_CONNECTED" not in source
    assert "host_confirmed: false" in (
        ROOT / "firmware/ukraine-status-panel-shelly-stage-qa.yaml").read_text()


def main():
    """Check source contracts without device access or firmware changes."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    validate()
    logger.info("SHELLY_NEXT_REFRESH_STATIC=PASS atomic clamp1_300s")


if __name__ == "__main__":
    main()
