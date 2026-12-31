#!/usr/bin/env python3
"""Sign the public firmware and make the files for a GitHub release.

What it does: signs the freshly built firmware with the project key, checks
the signature with the public key from the repository, and writes:

    usp-<version>.factory.bin  first installation over USB
    usp-<version>.ota.bin      update over Wi-Fi
    manifest.json              version, file names and checksums

A panel accepts only updates signed with the key it already knows. If the
wrong key were used, no panel could be updated over Wi-Fi any more, so the
script stops when the key does not match security/public-update-key.pem.

Needs: Python 3 with loguru, cryptography and esptool (part of ESPHome).

Example:
    python scripts/sign-public-image.py BUILD_FOLDER private-key.pem dist
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from cryptography.hazmat.primitives.serialization import (
    load_pem_private_key, load_pem_public_key)
from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_KEY = ROOT / "security/public-update-key.pem"
PROFILE = (ROOT / "firmware"
           / "ukraine-status-panel-public-first-flash-0.115.483-dev.yaml")
APP_OFFSET = 0x10000  # place of the firmware inside the USB image


def profile_version(profile: Path) -> str:
    """Read the version from the public profile."""
    text = profile.read_text(encoding="utf-8")
    found = re.search(r'(?m)^  firmware_version: "([0-9A-Za-z.-]+)"$', text)
    if not found:
        raise SystemExit("No firmware version in the public profile")
    return found.group(1)


def check_key(private: Path, public: Path) -> None:
    """Stop when the private key does not belong to the published one."""
    given = load_pem_private_key(private.read_bytes(), None).public_key()
    known = load_pem_public_key(public.read_bytes())
    if given.public_numbers() != known.public_numbers():
        raise SystemExit("This key does not match the key of the panels")


def espsecure(command: str, *options: str) -> None:
    """Run one command of Espressif's signing tool."""
    subprocess.run([sys.executable, "-m", "espsecure", command,
                    "--version", "2", *options], check=True)


def sign(app: Path, key: Path, output: Path) -> bytes:
    """Sign the firmware, check the result and return it."""
    espsecure("sign-data", "--keyfile", str(key), "--output", str(output),
              str(app))
    espsecure("verify-signature", "--keyfile", str(key), str(output))
    return output.read_bytes()


def usb_image(factory: Path, app: bytes, signed: bytes) -> bytes:
    """Put the signed firmware into the USB image instead of the plain one."""
    image = factory.read_bytes()
    if image[APP_OFFSET:] != app:
        raise SystemExit("The USB image does not hold this firmware")
    return image[:APP_OFFSET] + signed


def manifest(version: str, signed: bytes) -> dict:
    """Describe the files for the panel and for the browser installer."""
    name = f"usp-{version}"
    return {
        "name": "Ukraine Status Panel",
        "version": version,
        "new_install_prompt_erase": True,
        "new_install_improv_wait_time": 30,
        "builds": [{
            "chipFamily": "ESP32-S3",
            "parts": [{"path": f"{name}.factory.bin", "offset": 0}],
            "ota": {
                "path": f"{name}.ota.bin",
                "md5": hashlib.md5(signed).hexdigest(),
                "sha256": hashlib.sha256(signed).hexdigest(),
            },
        }],
    }


def main() -> None:
    """Sign one build and write the release files."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("build", type=Path,
                        help="folder with firmware.ota.bin")
    parser.add_argument("key", type=Path, help="private key, PEM")
    parser.add_argument("output", type=Path, help="folder for the result")
    parser.add_argument("--public-key", type=Path, default=PUBLIC_KEY)
    args = parser.parse_args()
    check_key(args.key, args.public_key)
    version = profile_version(PROFILE)
    args.output.mkdir(parents=True, exist_ok=True)
    app = args.build / "firmware.ota.bin"
    signed = sign(app, args.key, args.output / f"usp-{version}.ota.bin")
    image = usb_image(args.build / "firmware.factory.bin", app.read_bytes(),
                      signed)
    (args.output / f"usp-{version}.factory.bin").write_bytes(image)
    (args.output / "manifest.json").write_text(
        json.dumps(manifest(version, signed), indent=2) + "\n",
        encoding="utf-8")
    logger.info("Signed release files for {} are in {}", version, args.output)


if __name__ == "__main__":
    main()
