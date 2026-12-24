#!/usr/bin/env python3
"""Bind QR432 Map frame diagnostics to the exact versioned YAML profile."""

import argparse
from hashlib import sha256
from pathlib import Path
import re

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/ukraine-status-panel-map-trace-source-0.115.432-dev.yaml"
HEADER = ROOT / "components/variants/qr432/usp_map_transition_trace.h"


def check():
    """Require real QR432 hooks and the three conservative trace outcomes."""
    source = SOURCE.read_text()
    trace = HEADER.read_text()
    match = re.search(r"\d+\.\d+\.\d+-dev", SOURCE.name)
    assert match is not None
    assert f'firmware_version: "{match.group()}"' in source
    assert "usp_map_transition_trace.h" in source
    assert "MAP_LOAD from=%d to=%d" in trace
    assert "MAP_FRAME_MISSING from=%d to=%d" in trace
    assert "MAP_FRAME from=%d to=%d" in trace
    assert "LV_EVENT_REFR_READY" in trace
    assert "LV_EVENT_RENDER_START" in trace
    return sha256(SOURCE.read_bytes()).hexdigest()


def main():
    """Run a static QR432 source-scoped diagnostic contract check."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("R433_ACTIVE_QR432_MAP_BINDING=PASS source_sha={}", check())


if __name__ == "__main__":
    main()
