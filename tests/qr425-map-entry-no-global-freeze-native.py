#!/usr/bin/env python3
"""Fail-closed negative test cases for isolated QR425 Map entry source."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/qr425-map-entry-no-global-freeze-static.py"


def validator():
    """Load static release candidate checks without physical I/O."""
    spec = spec_from_file_location("qr425_map_audit", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def must_reject(module, source):
    """Require a single unsafe source mutation to fail hard."""
    try:
        module.check_source(source)
    except (ValueError, AssertionError, KeyError):
        return 1
    raise AssertionError("Unsafe QR425 source accepted")


def mutations(source):
    """Generate independent unsafe edits around gate and map scheduling."""
    yield source.replace("QR425_MAP_ENTRY ms=%lu",
                         "MAP_ENTRY_LOG_REMOVED", 1)
    yield source.replace("QR425_PALETTE_BEGIN ms=%lu",
                         "PALETTE_START_LOG_MISSING", 1)
    yield source.replace("QR425_PALETTE_END ms=%lu",
                         "PALETTE_END_LOG_MISSING", 1)
    yield source.replace("      # QR425: redraw cached map regions",
                         "      lv_timer_set_period(refresh_timer, 2000UL);\n"
                         "      # QR425: redraw cached map regions", 1)
    yield source.replace("            - lambda: |-\n                lv_obj_t *regions[]",
                         "            - delay: 1ms\n"
                         "            - lambda: |-\n                lv_obj_t *regions[]", 1)
    yield source.replace("                      count: 13\n",
                         "                      count: 12\n", 1)
    yield source.replace("                      count: 13\n",
                         "                      count: 13\n"
                         "                      # unsafe delayed redraw\n"
                         "                        - delay: 20ms\n", 1)
    yield source.replace("usp_alert_region_batch::render(\n                    20U, 5U",
                         "usp_alert_region_batch::discard(\n                    20U, 5U", 1)
    yield source.replace("id(alert_map_applied_palette) =",
                         "id(alert_map_applied_palette_unused) =", 1)
    yield source.replace("mode: queued\n    max_runs: 2\n",
                         "mode: restart\n    max_runs: 2\n", 1)


def main():
    """Check ten negative mutations and immutable original provenance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = validator()
    module.check_original_provenance()
    source = module.NEW.read_text(encoding="utf-8")
    assert module.check_source(source)
    count = 0
    for changed in mutations(source):
        if changed == source:
            raise AssertionError("Negative case failed to mutate source")
        count += must_reject(module, changed)
    assert count == 10
    logger.info("QR425_MAP_ENTRY_NEGATIVE=PASS cases={} no_device_contact=1",
                count)


if __name__ == "__main__":
    main()
