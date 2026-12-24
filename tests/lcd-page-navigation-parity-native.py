#!/usr/bin/env python3
"""Review production and host LVGL page navigation without ESP32 access."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
METHODS = ("show_page", "show_next_page", "show_prev_page")


def method_body(source, name):
    """Return the bounded body of a known LVGL navigation method."""
    token = f"void LvglComponent::{name}("
    position = source.find(token)
    if position < 0:
        raise AssertionError(f"Missing {name}")
    opening = source.index("{", position)
    depth = 0
    for offset in range(opening, len(source)):
        if source[offset] == "{":
            depth += 1
        elif source[offset] == "}":
            depth -= 1
            if depth == 0:
                return source[opening:offset + 1]
    raise AssertionError(f"Unterminated {name}")


def require_parity(production, host):
    """Guard the three real page-navigation methods against divergence."""
    blocks = {}
    for name in METHODS:
        left = method_body(production, name)
        right = method_body(host, name)
        if left != right:
            raise AssertionError(f"Host LVGL parity broke: {name}")
        blocks[name] = left
    return blocks


def check_contract(blocks):
    """Prove navigation updates the page field before calling show_page."""
    normal = blocks["show_page"]
    assert "if (index >= this->pages_.size())" in normal
    assert "this->current_page_ = index;" in normal
    for name in ("show_next_page", "show_prev_page"):
        fragment = blocks[name]
        assert fragment.index("this->current_page_ = ") < fragment.index(
            "this->show_page(")
        assert "->skip" in fragment
        assert "return;" in fragment


def test_regressions(production, host):
    """Ensure synthetic source drift cannot pass the host parity gate."""
    blocks = require_parity(production, host)
    check_contract(blocks)
    for old, replacement in (
        ("if (index >= this->pages_.size())",
         "if (index > this->pages_.size())"),
        ("this->current_page_ = index;", "this->current_page_ = 0;"),
    ):
        invalid = host.replace(old, replacement, 1)
        try:
            require_parity(production, invalid)
        except AssertionError:
            continue
        raise AssertionError("Failed to reject navigation source drift")
    return len(METHODS) + 2 + 2


def main():
    """Run a purely static contract check; do not build or flash."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source = (ROOT / "components/lvgl/lvgl_esphome.cpp").read_text()
    host = (ROOT / "components/lvgl/lvgl_esphome_host.cpp").read_text()
    count = test_regressions(source, host)
    logger.info("LCD_PAGE_NAVIGATION_PARITY=PASS checks={} host_only=True",
                count)


if __name__ == "__main__":
    main()
