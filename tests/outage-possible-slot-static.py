#!/usr/bin/env python3
"""Require YASNO Possible intervals to survive parsing and reach both LCD timelines."""
from pathlib import Path
from loguru import logger
ROOT=Path(__file__).resolve().parents[1]
H=(ROOT/"components/usp_outage/outage_client.h").read_text()
C=(ROOT/"components/usp_outage/outage_client.cpp").read_text()
Y=(ROOT/"firmware/ukraine-status-panel.yaml").read_text()
assert "POSSIBLE = 3" in H
assert 'value == "Possible"' in C and "SlotType::POSSIBLE" in C
assert Y.count("type != 2 && type != 3") == 3
assert Y.count("type == 2 ? 0xDC3545 : 0xFACC15") == 2
logger.info("OUTAGE_POSSIBLE_SLOT_STATIC=PASS parser=Possible timelines=2 definite=red possible=yellow")
