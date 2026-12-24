#!/usr/bin/env python3
"""Verify QR427 Map-exit route parser against its actual source markers."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PARSER = ROOT / "scripts/qr427-map-exit-trace-analyzer.py"
SOURCE = ROOT / "firmware/ukraine-status-panel-map-exit-probe-source-0.115.427-dev.yaml"
PROOF = ROOT / "artifacts/0.115.427-dev-map-exit-probe-source-only-20261114"


def analyzer():
    """Load the real parser without a device session."""
    spec = spec_from_file_location("qr427_map_exit_analyzer", PARSER)
    code = module_from_spec(spec)
    spec.loader.exec_module(code)
    return code


def log_sample():
    """Build three synthetic routes and matching completed LVGL profiles."""
    lines = []
    for page, base, frame in ((0, 1000, 9), (2, 4000, 34), (6, 7000, 14)):
        lines.extend([
            f"[I][usp.qr427]: QR427_MAP_EXIT_REQ ms={base} from=1 to={page}",
            f"[I][usp.qr427]: QR427_MAP_EXIT_ON_LOAD ms={base+11} from=1 to={page}",
            f"[I][usp.transition]: TRANSITION_PROFILE page={page} "
            "animated=0 requested_ms=350 frames=2 "
            f"first_ms={frame} end_ms={frame+15} loaded_ms=11 "
            "render_max_ms=8 gap_max_ms=24 loaded=1 complete=1 "
            "heap_before=100 heap_min=90 psram_before=1000 psram_min=900",
        ])
    return lines


def check_source():
    """Use pinned actual diagnostic markers and compilation SHA."""
    manifest = json.loads((PROOF / "source-only-manifest.json").read_text())
    assert sha256(SOURCE.read_bytes()).hexdigest() == manifest["source_sha256"]
    contents = SOURCE.read_text()
    assert contents.count("QR427_MAP_EXIT_REQ ms=%lu") == 2
    assert contents.count("QR427_MAP_EXIT_ON_LOAD ms=%lu") == 1
    assert "usp_transition::probe().finish();" in contents
    header = ROOT / "firmware/include/usp_transition_probe.h"
    assert "TRANSITION_PROFILE page=%d" in header.read_text()


def check_results():
    """Check the three independent routes without asserting a visual fix."""
    parser = analyzer()
    events, unmatched = parser.scan(log_sample())
    result = parser.summarize(events, unmatched)
    assert result["map_exit_requests"] == 3
    assert result["unmatched_total"] == 0
    assert result["incomplete_requests"] == 0
    assert result["status"] == "ROUTE_TIMING_SAMPLES_OPTICAL_UNVERIFIED"
    for name in parser.ROUTES.values():
        route = result["routes"][name]
        assert route["requests"] == route["render_profiles"] == 1
        assert route["complete_profiles"] == route["on_load_matched"] == 1
        assert route["on_load_ms_max"] == 11
    assert result["routes"]["Map_to_Weather"]["first_lvgl_render_ms_p95"] == 34
    assert result["visual_flicker_proven_resolved"] is False


def main():
    """Run local marker and synthetic parser tests only."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_source()
    check_results()
    logger.info("QR427_MAP_EXIT_TRACE_STATIC=PASS routes=3 profiles3 "
                "optical=UNVERIFIED")


if __name__ == "__main__":
    main()
