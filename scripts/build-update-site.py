#!/usr/bin/env python3
"""Build the GitHub Pages site: the installer and the lists of versions.

Input: folders with the files of a release (see sign-public-image.py). Give
the newest beta, the newest stable release, or both.

Result:
    index.html, manifest.json   installation over USB from the browser
    firmware/stable/            list and files for "Stable"
    firmware/beta/              list and files for "Beta"
    spotify-callback/           return page for the Spotify login

The browser installs the stable release; the beta only while there is no
stable one. The beta list always names the newest version of the two.

Needs: Python 3 with loguru. Nothing is published by this script.

Example:
    python scripts/build-update-site.py _site --beta dist
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "web-installer"


def read_release(folder: Path) -> dict:
    """Read the list of one release and check the update file."""
    data = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    ota = data["builds"][0]["ota"]
    digest = hashlib.sha256((folder / ota["path"]).read_bytes()).hexdigest()
    if digest != ota["sha256"]:
        raise SystemExit(f"Wrong checksum: {ota['path']}")
    return data


def newer(beta: dict | None, stable: dict | None) -> bool:
    """True when the beta is newer than the stable release."""
    if beta is None or stable is None:
        return beta is not None

    def core(data: dict) -> tuple[int, ...]:
        return tuple(map(int, data["version"].split("-")[0].split(".")))

    # With the same numbers the stable release comes after its betas.
    return core(beta) > core(stable)


def copy_release(folder: Path, data: dict, target: Path) -> None:
    """Copy the list and both firmware files of one release."""
    target.mkdir(parents=True)
    build = data["builds"][0]
    for name in (build["ota"]["path"], build["parts"][0]["path"]):
        shutil.copyfile(folder / name, target / name)
    shutil.copyfile(folder / "manifest.json", target / "manifest.json")


def installer_list(data: dict, channel: str) -> dict:
    """The same list for the installer page, with paths from the site root."""
    result = json.loads(json.dumps(data))
    build = result["builds"][0]
    build["parts"][0]["path"] = (
        f"firmware/{channel}/{build['parts'][0]['path']}")
    del build["ota"]
    return result


def copy_pages(site: Path) -> None:
    """Copy the installer page with its program and the Spotify page."""
    site.mkdir(parents=True)
    for name in ("index.html", "README.md"):
        shutil.copyfile(INSTALLER / name, site / name)
    for name in ("vendor", "spotify-callback"):
        shutil.copytree(INSTALLER / name, site / name)


def main() -> None:
    """Build the site in a new folder."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("site", type=Path, help="new folder for the site")
    parser.add_argument("--beta", type=Path, help="files of the newest beta")
    parser.add_argument("--stable", type=Path, help="files of the release")
    args = parser.parse_args()
    if not (args.beta or args.stable):
        parser.error("give --beta, --stable or both")
    beta = read_release(args.beta) if args.beta else None
    stable = read_release(args.stable) if args.stable else None
    copy_pages(args.site)
    if stable:
        copy_release(args.stable, stable, args.site / "firmware/stable")
    use_beta = newer(beta, stable)
    copy_release(args.beta if use_beta else args.stable,
                 beta if use_beta else stable, args.site / "firmware/beta")
    first = installer_list(stable or beta, "stable" if stable else "beta")
    (args.site / "manifest.json").write_text(
        json.dumps(first, indent=2) + "\n", encoding="utf-8")
    logger.info("Site is ready in {}: installs {}", args.site,
                first["version"])


if __name__ == "__main__":
    main()
