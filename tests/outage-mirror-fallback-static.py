#!/usr/bin/env python3
"""Guard the fail-closed DTEK mirror fallback for empty emergency YASNO days."""
from pathlib import Path
from loguru import logger
ROOT=Path(__file__).resolve().parents[1]
H=(ROOT/'components/usp_outage/outage_client.h').read_text()
C=(ROOT/'components/usp_outage/outage_client.cpp').read_text()
assert 'raw.githubusercontent.com/Baskerville42/outage-data-ua' in C
assert '"fact", "data", day_key, group_key' in C
assert '"GPV%u.%u"' in C
assert 'DayStatus::EMERGENCY' in C and 'DayStatus::WAITING' in C
assert 'mirror_day.count > 0' in C
assert 'mirror_day.status = next.today.status' in C
for token in ('"no"','"yes"','"first"','"second"','"maybe"','"mfirst"','"msecond"'):
    assert token in C, token
assert 'fetch_mirror_day_json_' in H and 'parse_mirror_day_' in H
logger.info('OUTAGE_MIRROR_FALLBACK_STATIC=PASS empty_emergency_waiting_only stream_path=fact/data/day/GPV half_hour=1')
