#!/usr/bin/env python3
"""Build the public first-flash profile from the 0.115.483 panel profile.

What it does: takes the full private profile and removes everything a new
owner cannot use before the first setup: the Web UI, Spotify, network
firmware updates, the Native API and every password. What stays is the
screen, the public data sources and the Wi-Fi setup (setup access point
and Improv over USB).

Needs: Python 3 with loguru, and generate-public-first-flash.py next to
this file. It reuses the checks of that older generator.

Result: one YAML file, ready for `esphome compile`. Nothing is flashed.

Example:
    python scripts/generate-public-first-flash-483.py \
        firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml \
        firmware/ukraine-status-panel-public-first-flash-0.115.483-dev.yaml
"""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import re
from types import ModuleType

from loguru import logger

BASE = Path(__file__).with_name("generate-public-first-flash.py")

IDENTITY_OLD = """esphome:
  build_path: .esphome/build/usp-features-preview-0-115-483
  name: "${device_name}"
  friendly_name: "${friendly_name}"
  comment: "Waveshare ESP32-S3-Touch-LCD-7B hardware bring-up"
"""
IDENTITY_NEW = """esphome:
  build_path: .esphome/build/usp-public-first-flash-0-115-483
  name: "${device_name}"
  friendly_name: "${friendly_name}"
  name_add_mac_suffix: true
  comment: "Ukraine Status Panel public first-flash image"
"""

# The public network page has no Web UI address to show, so the shared
# refresh script is replaced by a shorter one and must not run too early.
READY_OLD = "              - lambda: return id(settings_section_value) == 4;\n"
READY_NEW = ("              - lambda: return id(lcd_navigation_ready) "
             "&& id(settings_section_value) == 4;\n")

QR_PAGE_LOAD = (
    "          - lambda: |-\n"
    "              lv_obj_add_flag(id(settings_web_qr_overlay), "
    "LV_OBJ_FLAG_HIDDEN);\n")
QR_SECTION = ("          lv_obj_add_flag(id(settings_web_qr_overlay), "
              "LV_OBJ_FLAG_HIDDEN);\n")

# AI keys are typed in the Web UI only, so the public image hides the page
# button. The client itself stays: without a key it sends no requests.
AI_BUTTON = "              id: settings_ai483_button\n"
AI_LIST_OLD = "      - usp_neptun\n      - usp_fuel\n"
AI_LIST_NEW = "      - usp_ai_direct\n" + AI_LIST_OLD

# After flashing, ESP Web Tools talks to the panel at 115200 baud. Improv
# shares the log port, so any other speed breaks Wi-Fi setup in the browser.
SERIAL_OLD = "  baud_rate: 460800\n"
SERIAL_NEW = "  baud_rate: 115200\n"

# Without the SvitloBot client there is nobody to report the power state to.
SVITLO_LINE = ("          id(svitlobot_client).observe_power("
               "state == usp_mains_state::State::ON);\n")

# These two headers read Spotify answers, and that component is not included.
SPOTIFY_HEADERS = ("    - include/usp_spotify_next.h\n"
                   "    - include/usp_spotify_skip.h\n")

EXTRA_FORBIDDEN = ("svitlobot_client", "web_group_", "usp_webui_qr",
                   "settings_web_qr", "qrcode:", "\nweb_server:\n",
                   "usp_web_auth", "usp_secret_text")


def load_base() -> ModuleType:
    """Import the older generator; its file name is not a module name."""
    spec = importlib.util.spec_from_file_location("usp_public_base", BASE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replace_network(base: ModuleType, text: str) -> str:
    """Swap private Wi-Fi and network updates for the open setup network."""
    pattern = re.compile(r"(?ms)^ota:\n.*?^captive_portal:\n")
    if len(pattern.findall(text)) != 1:
        raise RuntimeError("expected one OTA/Wi-Fi/captive portal section")
    return pattern.sub(lambda _: base.NETWORK_NEW, text)


def strip_web_sorting(text: str) -> str:
    """Remove Web UI placement hints left on night mode and theme settings."""
    pattern = re.compile(
        r"(?m)^    web_server:\n"
        r"      sorting_group_id: web_group_settings\n"
        r"      sorting_weight: -?\d+\n")
    result, count = pattern.subn("", text)
    if count == 0:
        raise RuntimeError("no Web UI placement hints found")
    return result


def strip_qr(base: ModuleType, text: str) -> str:
    """Remove the QR code that leads to the Web UI, and its scripts."""
    text = base.replace_once(
        text, "    - include/usp_webui_qr_url.h\n", "", "QR header")
    text = base.replace_once(text, QR_PAGE_LOAD, "", "QR page load")
    text = base.restore_public_network_widths(text)
    text = base.remove_qr_ui_objects(text)
    text = base.restore_public_network_refresh(text)
    text = base.replace_once(text, READY_OLD, READY_NEW, "network page ready")
    return base.replace_once(text, QR_SECTION, "", "QR section change")


def strip_private_features(base: ModuleType, text: str) -> str:
    """Remove links from shared code to features the public image lacks."""
    text = base.replace_once(
        text, base.SPOTIFY_STAGE4_NAV_CLEANUP, "", "Spotify windows")
    text = base.replace_once(text, SPOTIFY_HEADERS, "", "Spotify headers")
    text = base.replace_once(text, SVITLO_LINE, "", "SvitloBot power state")
    text = base.replace_once(text, AI_LIST_OLD, AI_LIST_NEW, "AI component")
    text = base.replace_once(
        text, AI_BUTTON, AI_BUTTON + "              hidden: true\n",
        "AI page button")
    return base.replace_once(
        text, "    - include/usp_web_auth.h\n", "", "Web password header")


def verify(base: ModuleType, text: str) -> None:
    """Stop if a password, network control or private feature is left."""
    # The one allowed mention is a comment about the ESP-IDF version.
    checked = text.replace("(usp_ota_guard uses mbedtls/sha256.h)", "")
    leaked = [token for token in base.FORBIDDEN_WEB + EXTRA_FORBIDDEN
              if token in checked]
    if leaked:
        raise RuntimeError(f"public profile still contains: {leaked}")
    if "!secret" in text:
        raise RuntimeError("public profile contains secret references")
    if re.search(r"(?m)^(?:api|ota):", text):
        raise RuntimeError("public profile exposes Native API or OTA")
    if not re.search(r"(?m)^    components: \[.*\bcaptive_portal\b", text):
        raise RuntimeError("project captive portal copy is not used")


def generate(source: Path) -> str:
    """Return the public profile text made from the full profile."""
    base = load_base()
    text = base.replace_once(
        source.read_text(encoding="utf-8"), IDENTITY_OLD, IDENTITY_NEW,
        "identity")
    text = base.remove_native_api(text)
    text = replace_network(base, text)
    text = base.replace_spotify_presentation(text)
    text = base.strip_marked_blocks(text, "WEB_RUNTIME")
    text = base.strip_marked_blocks(text, "PRIVATE_UPDATE")
    text = strip_qr(base, text)
    text = strip_web_sorting(text)
    text = strip_private_features(base, text)
    text = base.replace_once(text, SERIAL_OLD, SERIAL_NEW, "serial speed")
    verify(base, text)
    return text


def main() -> None:
    """Write the profile, or check that the saved one is up to date."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="full .483 profile")
    parser.add_argument("output", type=Path, help="public profile to write")
    parser.add_argument("--check", action="store_true",
                        help="only compare the output file, write nothing")
    args = parser.parse_args()
    text = generate(args.source)
    if args.check:
        if args.output.read_text(encoding="utf-8") != text:
            raise SystemExit("Public profile is out of date: rebuild it")
        logger.info("Public profile is up to date: {}", args.output)
        return
    args.output.write_text(text, encoding="utf-8")
    logger.info("Public profile written, not tested on a panel: {}",
                args.output)


if __name__ == "__main__":
    main()
