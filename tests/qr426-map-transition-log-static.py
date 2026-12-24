#!/usr/bin/env python3
"""Check QR426 Map timing analyzer against real inherited firmware markers."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/qr426-map-transition-log-analyzer.py"
SOURCE = ROOT / "firmware/ukraine-status-panel-map-localize-cache-source-0.115.426-dev.yaml"
EXPECTED = "87023a3e8d9f39ddadd84de7f5737249bdd8678ba2fd620435a92594d4ca5aa6"


def analyzer():
    """Load the data-only script without running command line main."""
    spec = spec_from_file_location("qr426_log_analyzer", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def known_markers():
    """Require inherited QR425 timing marker names in installed QR426 source."""
    assert sha256(SOURCE.read_bytes()).hexdigest() == EXPECTED
    source = SOURCE.read_text()
    for marker in ("QR425_MAP_ENTRY ms=%lu", "QR425_PALETTE_BEGIN ms=%lu",
                   "QR425_PALETTE_END ms=%lu",
                   "Rendered frame revision=%s changes=%u duration=%lu ms"):
        assert source.count(marker) == 1


def synthetic_sample():
    """Use fabricated lines as unit fixtures, never actual optical evidence."""
    return (
        "[I][usp.map]: QR425_MAP_ENTRY ms=1000 cached=1 target=2",
        "[I][usp.map]: QR425_PALETTE_BEGIN ms=1003",
        "[I][usp.map]: QR425_PALETTE_END ms=1024 palette=2",
        "[I][usp.render]: Rendered frame revision=test changes=5 duration=43 ms",
        "[I][usp.map]: QR425_MAP_ENTRY ms=3500 cached=2 target=2",
        "[I][usp.render]: Rendered frame revision=test2 changes=0 duration=7 ms",
    )


def main():
    """Validate exact aggregate counts and no fake optical PASS."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    known_markers()
    r = analyzer().summarize(synthetic_sample())
    assert r["map_entries"] == 2
    assert r["entry_palette_mismatch"] == 1
    assert r["palette_transactions_completed"] == 1
    assert r["palette_duration_ms_max"] == 21
    assert r["palette_over_16ms_count"] == 1
    assert r["render_frames"] == 2
    assert r["render_duration_ms_max"] == 43
    assert r["render_over_40ms_count"] == 1
    assert r["timing_is_not_optical_acceptance"] is True
    assert r["causal_jitter_conclusion"] == "NOT_DETERMINABLE_FROM_LOG_ALONE"
    assert r["device_network_calls"] == r["usb_uart_opens"] == r["ota_attempts"] == 0
    logger.info("QR426_MAP_TRANSITION_LOG_STATIC=PASS markers4 "
                "fixture_entries2 no_optical_claim=true")


if __name__ == "__main__":
    main()
