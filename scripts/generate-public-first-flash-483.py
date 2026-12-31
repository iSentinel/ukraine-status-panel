#!/usr/bin/env python3
"""Build the public profile from the 0.115.483 panel profile.

What it does: takes the full private profile and removes only what belongs
to one owner: the Wi-Fi name and password, the Native API with its key and
the private network update. The Web UI and Spotify stay, so a new owner can
set up everything without building the firmware. Updates come from GitHub:
the parts for them are in firmware/public-update/.

Needs: Python 3 with loguru.

Result: one YAML file, ready for `esphome compile`. Nothing is flashed.

Example:
    python scripts/generate-public-first-flash-483.py \
        firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml \
        firmware/ukraine-status-panel-public-first-flash-0.115.483-dev.yaml
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re

from loguru import logger

# Version of the public build. A beta has a suffix such as "-beta.1";
# a stable release has only the three numbers. Raise it for every release.
PUBLIC_VERSION = "0.115.483-beta.1"

PARTS = Path(__file__).resolve().parents[1] / "firmware" / "public-update"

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
  comment: "Ukraine Status Panel public image"
"""

PRIVATE_VERSION = '  firmware_version: "0.115.483-dev"\n'
PRIVATE_NOTES = """\
  ota_trust_key_id: "ed25519:10ac93051fa3c7d5"
  ota_update_policy: "ENCRYPTED OTA / MANIFEST CHECK ONLY / WEB OTA OFF"
"""

WIFI_LOGIN = """\
# First bring-up deliberately does not depend on your private Wi-Fi secrets.
# It will expose an ESPHome fallback AP after flashing.
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
"""
WIFI_OPEN = """\
# No Wi-Fi name or password is built in. The owner enters them over USB or
# through the setup access point; the panel keeps them after updates.
wifi:
"""
ACCESS_POINT_OLD = """\
    ssid: "${friendly_name} Fallback"
    ap_timeout: 90s
captive_portal:
"""
ACCESS_POINT_NEW = """\
    ssid: "${friendly_name} Setup"
    ap_timeout: 15s
captive_portal:

improv_serial:

# The open setup access point and USB setup close after this time.
provisioning:
  timeout: 15min
"""

# Every update must be signed. The key itself is never in the repository.
SIGNING_OLD = "      enable_ota_rollback: true\n"
SIGNING_NEW = SIGNING_OLD + """\
      # The panel refuses an update that is not signed with the project key.
      # GitHub signs the image after the build (publish-beta.yml).
      signed_ota_verification:
        signing_scheme: rsa3072
"""

# After flashing, ESP Web Tools talks to the panel at 115200 baud. Improv
# shares the log port, so any other speed breaks Wi-Fi setup in the browser.
SERIAL_OLD = "  baud_rate: 460800\n"
SERIAL_NEW = "  baud_rate: 115200\n"

INCLUDE = "    - include/usp_web_auth.h\n"
UPDATE_INCLUDES = """\
    - ../components/usp_ota_guard/version_policy.h
    - include/usp_online_update.h
"""

# The line "Update policy: Manual" gives its place to the update button.
FIRMWARE_ROW = re.compile(
    r"(                    id: (?:i18n_070|settings_firmware_value)\n"
    r"(?:                    (?!y:).*\n)*?)                    y: 62\n")
POLICY_ROW = re.compile(
    r"(                - label:\n                    id: i18n_07[12]\n)"
    r"(                    height: 32\n)")
PASSWORD_BUTTON = "                # WEB_RUNTIME_BEGIN: physical-web-password-reset\n"
WINDOW_PLACE = "        # NEARBY_FUEL_BEGIN: fuel-window\n"
TICK_PLACE = "      - script.execute: whats_new_tick\n"

FORBIDDEN = ("!secret", "ota_guard", "\napi:\n", "platform: esphome\n",
             "ota_trust_key_id")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    """Replace one known block, or stop when the source has changed."""
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected 1 block, found {count}")
    return text.replace(old, new, 1)


def remove_once(text: str, pattern: str, label: str) -> str:
    """Remove one block found by a pattern, or stop."""
    result, count = re.subn(pattern, "", text)
    if count != 1:
        raise RuntimeError(f"{label}: expected 1 block, found {count}")
    return result


def part(name: str) -> str:
    """Read one piece of the online update from firmware/public-update/."""
    return (PARTS / f"{name}.yaml").read_text(encoding="utf-8")


def remove_private(text: str) -> str:
    """Remove the owner's network, keys and private update."""
    text = replace_once(text, PRIVATE_NOTES, "", "private update notes")
    text = remove_once(text, r"(?ms)^api:\n.*?(?=^# Keep the OTA rollback)",
                       "Native API")
    text = remove_once(text, r"(?m)^ota:\n  - platform: esphome\n"
                       r"    encryption: \{\}\n\n", "private update")
    for name, count in (("PRIVATE_UPDATE", 2), ("WEB_RUNTIME", 1)):
        block = "ota-trust-status" if name == "WEB_RUNTIME" else r"[\w-]+"
        text, found = re.subn(
            rf"(?ms)^ *# {name}_BEGIN: {block}\n.*?^ *# {name}_END: {block}\n",
            "", text)
        if found != count:
            raise RuntimeError(f"{name}: expected {count}, found {found}")
    text = replace_once(text, WIFI_LOGIN, WIFI_OPEN, "Wi-Fi login")
    text = replace_once(text, ACCESS_POINT_OLD, ACCESS_POINT_NEW,
                        "access point")
    return replace_once(text, "!secret spotify_client_id", '""',
                        "Spotify Client ID")


def add_update_button(text: str) -> str:
    """Put the update button into Settings - System."""
    text, moved = FIRMWARE_ROW.subn(r"\1                    y: 50\n", text)
    text, hidden = POLICY_ROW.subn(
        r"\1                    hidden: true\n\2", text)
    if (moved, hidden) != (2, 2):
        raise RuntimeError(f"System page rows changed: {moved}, {hidden}")
    return replace_once(text, PASSWORD_BUTTON,
                        part("button") + PASSWORD_BUTTON, "update button")


def add_online_update(text: str) -> str:
    """Add the check for new versions and the update window."""
    text = replace_once(text, INCLUDE, INCLUDE + UPDATE_INCLUDES, "includes")
    text = replace_once(text, "\n  on_boot:\n", "\n  on_boot:\n" + part("boot"),
                        "start")
    text = replace_once(text, SIGNING_OLD, SIGNING_NEW, "signature check")
    text = replace_once(text, "\nsafe_mode:\n",
                        "\n" + part("config") + "safe_mode:\n", "update source")
    for section, name in (("globals", "globals"), ("script", "scripts")):
        text = replace_once(text, f"\n{section}:\n",
                            f"\n{section}:\n" + part(name), section)
    text = replace_once(text, WINDOW_PLACE, part("window") + WINDOW_PLACE,
                        "update window")
    text = replace_once(
        text, TICK_PLACE,
        TICK_PLACE + "      - script.execute: online_update_tick\n", "timer")
    return add_update_button(text)


def verify(text: str) -> None:
    """Stop if anything private is left or the updates are not signed."""
    leaked = [token for token in FORBIDDEN if token in text]
    if leaked:
        raise RuntimeError(f"public profile still contains: {leaked}")
    if "signed_ota_verification:" not in text:
        raise RuntimeError("public profile accepts unsigned updates")
    if not re.search(r"(?m)^    components: \[.*\bcaptive_portal\b", text):
        raise RuntimeError("project captive portal copy is not used")


def generate(source: Path) -> str:
    """Return the public profile text made from the full profile."""
    text = source.read_text(encoding="utf-8")
    text = replace_once(text, IDENTITY_OLD, IDENTITY_NEW, "identity")
    text = replace_once(text, PRIVATE_VERSION,
                        f'  firmware_version: "{PUBLIC_VERSION}"\n', "version")
    text = remove_private(text)
    text = add_online_update(text)
    text = replace_once(text, SERIAL_OLD, SERIAL_NEW, "serial speed")
    # The version comparison is a separate file without the private updater.
    verify(text.replace("usp_ota_guard/version_policy.h", "")
           .replace("(usp_ota_guard uses mbedtls/sha256.h)", ""))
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
