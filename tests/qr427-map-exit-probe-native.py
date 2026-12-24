#!/usr/bin/env python3
"""Reject unsafe edits to the QR427 Map exit instrumentation contract."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger

SCRIPT = Path(__file__).with_name("qr427-map-exit-probe-static.py")


def module():
    """Load the exact source contract without invoking command line main."""
    spec = spec_from_file_location("qr427_exit_probe_validator", SCRIPT)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def mutations(text):
    """Break the three routes, scope and lifecycle one at a time."""
    yield text.replace("if (page != 0 && page != 2) return;",
                       "if (page != 0) return;", 1)
    yield text.replace("id(page_home).obj", "id(page_settings).obj", 1)
    yield text.replace("id(page_weather_full).obj", "id(page_map_full).obj", 1)
    yield text.replace("probe.begin(display, target, page, false)",
                       "probe.begin(display, target, page, true)", 1)
    yield text.replace("probe.begin(display, id(page_map_full).obj, 6, false)",
                       "probe.begin(display, id(page_map_full).obj, 6, true)", 1)
    yield text.replace("QR427_MAP_EXIT_ON_LOAD", "QR427_MAP_ENTER_ONLY", 1)
    yield text.replace("from == 1 && (page == 0 || page == 2 || page == 6)",
                       "from == 2 && (page == 0 || page == 2 || page == 6)", 1)
    yield text.replace("delay: 2000ms", "delay: 10000ms", 1)
    yield text.replace("id(qr427_map_exit_probe_finish).stop()",
                       "id(qr427_map_exit_probe_finish).start()", 1)
    yield text.replace("HOME_FAST_NAV first_paint=LVGL cache=DISABLED",
                       "HOME_FAST_NAV first_paint=UNKNOWN", 1)


def main():
    """Require ten deliberate instrumentation defects to fail closed."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checks = module()
    original = checks.SOURCE.read_text()
    checks.check_routes(original)
    checks.check_lifetime(original)
    failures = 0
    for candidate in mutations(original):
        assert candidate != original
        try:
            checks.check_routes(candidate)
            checks.check_lifetime(candidate)
        except (AssertionError, ValueError, KeyError):
            failures += 1
        else:
            raise AssertionError("A broken QR427 diagnostic hook was accepted")
    assert failures == 10
    logger.info("QR427_MAP_EXIT_PROBE_NEGATIVE=PASS cases={}", failures)


if __name__ == "__main__":
    main()
