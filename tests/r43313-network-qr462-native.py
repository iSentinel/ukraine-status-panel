#!/usr/bin/env python3
"""Check that the Settings QR opens only after a fresh network check."""

import argparse
from pathlib import Path
import re
import runpy

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / (
    "firmware/ukraine-status-panel-network-qr-preview-0.115.462-dev.yaml"
)


def cut(text, first, last):
    """Select the precise source block used by a contract check."""
    start = text.index(first)
    end = text.index(last, start + len(first))
    return text[start:end]


def check_events(text):
    """Refresh on connect, disconnect and tap, without waiting for polling."""
    wifi = cut(text, "\nwifi:\n", "\n  ap:\n")
    connected = cut(wifi, "  on_connect:\n", "  on_disconnect:\n")
    disconnected = wifi[wifi.index("  on_disconnect:\n"):]
    for event in (connected, disconnected):
        assert "- script.execute: refresh_settings_network" in event
    button = cut(text, "id: settings_web_qr_expand\n",
                 "\n          - obj:\n              id: settings_system_panel")
    actions = [
        "id(refresh_settings_network).execute();",
        "lv_obj_has_flag(id(settings_web_qr), LV_OBJ_FLAG_HIDDEN)",
        "lv_obj_remove_flag(id(settings_web_qr_overlay),",
    ]
    positions = [button.index(item) for item in actions]
    assert positions == sorted(positions)
    assert "- delay:" not in button


def check_order(text):
    """Require a synchronous repaint after LCD setup and on Network only."""
    body = cut(text, "  - id: refresh_settings_network\n",
               "\n  - id: localize_page_settings\n")
    guard = "id(lcd_navigation_ready) && id(settings_section_value) == 4"
    assert body.index(guard) < body.index("lvgl.page.is_showing:")
    assert "- delay:" not in body
    legacy = runpy.run_path(str(ROOT / "tests/webui-qr-lcd-static.py"))
    legacy["check_widget_ids"](text)
    legacy["check_live_binding"](text)
    legacy["check_context"](text)


def geometry(text):
    """Check the expanded hit area against the adjacent hint and card edge."""
    def value(widget, property_name):
        """Read the exact geometry field before the widget's actions."""
        block = text.split(f"id: {widget}\n", 1)[1].splitlines()[:9]
        regex = rf"^\s+{property_name}: (\d+)$"
        found = [re.fullmatch(regex, line) for line in block]
        return int(next(match[1] for match in found if match))

    button = "settings_web_qr_expand"
    hint = "settings_web_qr_hint"
    parent = "settings_network_panel"
    y = value(button, "y")
    height = value(button, "height")
    assert height == 48
    assert y > value(hint, "y") + value(hint, "height")
    assert y + height < value(parent, "height")


def main():
    """Run the supported source-only Settings checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=SOURCE)
    args = parser.parse_args()
    text = args.config.read_text()
    check_events(text)
    check_order(text)
    geometry(text)
    logger.info("Settings QR PASS, fresh at click, 48-pixel touch area")


if __name__ == "__main__":
    main()
