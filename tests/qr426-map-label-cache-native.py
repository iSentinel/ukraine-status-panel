#!/usr/bin/env python3
"""Fail-closed source mutation tests for the QR426 Map label cache."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger

SCRIPT = Path(__file__).with_name("qr426-map-label-cache-static.py")


def module():
    """Load static validator for deliberately broken source strings."""
    spec = spec_from_file_location("qr426_cache", SCRIPT)
    loaded = module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def mutations(text):
    """Generate unsafe cache, locale, dynamic and unrelated-source changes."""
    yield text.replace('initial_value: "255"\n', 'initial_value: "0"\n', 1)
    yield text.replace("id(map_static_localized_language) != id(ui_language)",
                       "id(map_static_localized_language) == id(ui_language)", 1)
    yield text.replace("id(map_static_localized_language) = id(ui_language)",
                       "id(map_static_localized_language) = 255", 1)
    yield text.replace("refresh_selected_threat_ui\n",
                       "refresh_selected_threat_ui_REMOVED\n", 1)
    yield text.replace("refresh_selected_region_name_ui\n",
                       "refresh_selected_region_name_ui_REMOVED\n", 1)
    yield text.replace("refresh_dashboard_map_ui\n",
                       "refresh_dashboard_map_ui_REMOVED\n", 1)
    yield text.replace("refresh_fullscreen_i18n\n",
                       "refresh_fullscreen_i18n_REMOVED\n", 1)
    yield text.replace("return id(ui_language) == 2;",
                       "return id(ui_language) == 1;", 1)
    yield text.replace("id: i18n_023\n", "id: i18n_404\n", 1)
    yield text.replace("id: page_map\n", "id: page_map_REMOVED\n", 1)


def main():
    """Refuse all ten deliberate source corruptions."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    test = module()
    data = test.NEW.read_text(encoding="utf-8")
    test.check_source(data)
    count = 0
    for mutant in mutations(data):
        assert mutant != data
        try:
            test.check_source(mutant)
        except (AssertionError, ValueError, KeyError):
            count += 1
        else:
            raise AssertionError("Unsafe QR426 mutation incorrectly accepted")
    assert count == 10
    logger.info("QR426_MAP_LABEL_CACHE_NEGATIVE=PASS cases={}", count)


if __name__ == "__main__":
    main()
