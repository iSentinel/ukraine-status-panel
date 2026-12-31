#!/usr/bin/env python3
"""Check signing and the update site on a computer, without a real build.

Uses a small made-up firmware and a temporary key. Checks that the signed
files fit together, that a wrong key is refused, and that both lists of
versions name the right files.

Usage: python tests/public-update-files.py
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def make_key(folder: Path, name: str) -> Path:
    """Write a temporary key pair and return the private file."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    private = folder / f"{name}.pem"
    private.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    (folder / f"{name}.pub").write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    return private


def run(script: str, *options: object) -> int:
    """Run a project script and return its exit code."""
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script),
         *map(str, options)], capture_output=True).returncode


def check_signing(work: Path) -> Path:
    """Sign a made-up firmware; a wrong key must be refused."""
    build, dist = work / "build", work / "dist"
    build.mkdir()
    app = bytes([0xE9]) + bytes(range(256)) * 256 + bytes(65535)
    (build / "firmware.ota.bin").write_bytes(app)
    (build / "firmware.factory.bin").write_bytes(bytes(0x10000) + app)
    key, other = make_key(work, "right"), make_key(work, "wrong")
    public = ("--public-key", work / "right.pub")
    assert run("sign-public-image.py", build, other, dist, *public) != 0
    assert not dist.exists(), "files were made with a wrong key"
    assert run("sign-public-image.py", build, key, dist, *public) == 0
    ota = next(dist.glob("*.ota.bin")).read_bytes()
    assert ota[:len(app)] == app and len(ota) == len(app) + 4096
    assert next(dist.glob("*.factory.bin")).read_bytes()[0x10000:] == ota
    return dist


def copy_as(dist: Path, target: Path, version: str) -> Path:
    """Make a second release with another version from the same files."""
    target.mkdir()
    data = json.loads((dist / "manifest.json").read_text())
    for file in dist.glob("*.bin"):
        name = file.name.replace(data["version"], version)
        (target / name).write_bytes(file.read_bytes())
    text = (dist / "manifest.json").read_text()
    (target / "manifest.json").write_text(
        text.replace(data["version"], version))
    return target


def listed(site: Path, name: str) -> str:
    """Return the version in one list; its update file must be correct."""
    data = json.loads((site / name / "manifest.json").read_text())
    ota = data["builds"][0]["ota"]
    file = (site / name / ota["path"]).read_bytes()
    assert hashlib.md5(file).hexdigest() == ota["md5"]
    return data["version"]


def check_site(work: Path, dist: Path) -> None:
    """Beta only, then a newer stable release, then a newer beta."""
    beta = copy_as(dist, work / "b", "1.2.3-beta.1")
    stable = copy_as(dist, work / "s", "1.2.3")
    later = copy_as(dist, work / "l", "1.3.0-beta.1")
    cases = ((("--beta", beta), "1.2.3-beta.1", None),
             (("--beta", beta, "--stable", stable), "1.2.3", "1.2.3"),
             (("--beta", later, "--stable", stable), "1.3.0-beta.1", "1.2.3"))
    for number, (options, want_beta, want_stable) in enumerate(cases):
        site = work / f"site{number}"
        assert run("build-update-site.py", site, *options) == 0
        assert listed(site, "firmware/beta") == want_beta
        assert (site / "firmware/stable").exists() == bool(want_stable)
        if want_stable:
            assert listed(site, "firmware/stable") == want_stable
        first = json.loads((site / "manifest.json").read_text())
        assert first["version"] == (want_stable or want_beta)
        assert (site / first["builds"][0]["parts"][0]["path"]).is_file()
        assert (site / "spotify-callback/index.html").is_file()


def main() -> None:
    """Run all checks in a temporary folder."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        check_site(work, check_signing(work))
    logger.info("PUBLIC_UPDATE_FILES=PASS")


if __name__ == "__main__":
    main()
