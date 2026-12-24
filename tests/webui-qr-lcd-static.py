#!/usr/bin/env python3
"""Check LCD Network QR wiring and safety without touching the device."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware/ukraine-status-panel.yaml"
HEADER = ROOT / "include/usp_webui_qr_url.h"


def check_widget_ids(text):
    """Require exactly one small/large QR and the modal controls."""
    required = (
        "settings_web_qr", "settings_web_qr_large",
        "settings_web_qr_overlay", "settings_web_qr_expand",
        "settings_web_qr_url", "settings_web_qr_url_large",
        "settings_web_qr_status", "settings_web_qr_close",
        "settings_web_qr_hint", "settings_web_qr_title",
    )
    for name in required:
        if text.count("id: " + name + "\n") != 1:
            raise AssertionError("Wrong QR widget count: " + name)
    if text.count("- qrcode:") != 2:
        raise AssertionError("Expected a normal and enlarged QR canvas")


def check_live_binding(text):
    """Require a Wi-Fi-derived URL, not a static IP or credential."""
    start = text.index("  - id: refresh_settings_network\n")
    end = text.index("  - id: localize_page_settings\n", start)
    source = text[start:end]
    expected = (
        "wifi->is_connected()", "network::get_ip_addresses()",
        "usp_webui_qr::local_url(true, ip)",
        "lv_qrcode_update(", "lv_qrcode_set_quiet_zone(",
        "const bool ready = !url.empty() && encoded;",
        "visibility(id(settings_web_qr), ready);",
        "visibility(id(settings_web_qr_expand), ready);",
        "visibility(id(settings_web_qr_status), !ready);",
        "lv_obj_add_flag(id(settings_web_qr_overlay), LV_OBJ_FLAG_HIDDEN);",
        "url != last_url", "usp_webui_qr::hint(id(ui_language), false)",
    )
    for value in expected:
        if value not in source:
            raise AssertionError("QR dynamic wiring missing: " + value)
    if "!secret" in source or "192.168." in source:
        raise AssertionError("QR leaks credentials or hardcodes a device")


def check_context(text):
    """Keep stable browser authentication and offline behavior."""
    if "    - include/usp_webui_qr_url.h\n" not in text:
        raise AssertionError("Missing native QR URL guard")
    wifi = text.index("wifi:\n")
    server = text.index("\nweb_server:\n")
    assert wifi < server
    web = text[server:server + 420]
    if ("  port: 80\n" not in web or "  auth:\n" not in web):
        raise AssertionError("QR HTTP path does not match protected UI")
    header = HEADER.read_text()
    for item in ("valid_ipv4", "local_url(bool connected,",
                 "return std::string(\"http://\") + ip + \"/\";"):
        if item not in header:
            raise AssertionError("Missing strict URL construction")


def main():
    """Run source-only checks with an ordinary help option."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    text = FIRMWARE.read_text()
    check_widget_ids(text)
    check_live_binding(text)
    check_context(text)
    logger.info("WEBUI_QR_LCD_STATIC=PASS dynamic_ip=True offline_hide=True"
                " fullscreen=True credentials_in_url=False")


if __name__ == "__main__":
    main()
