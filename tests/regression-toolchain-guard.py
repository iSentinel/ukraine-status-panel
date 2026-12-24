#!/usr/bin/env python3
"""Verify that the regression runner refuses an unpinned ESPHome version."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts/run-regression.sh"


def fake_esphome(directory: Path, version: str) -> Path:
    """Create a minimal executable that reports one ESPHome version."""
    path = directory / f"esphome-{version}"
    path.write_text(f"#!/bin/sh\necho 'Version: {version}'\n")
    path.chmod(0o755)
    return path


def run_check(binary: Path) -> subprocess.CompletedProcess[str]:
    """Run only the regression toolchain preflight with one fake binary."""
    env = os.environ.copy()
    env["ESPHOME_BIN"] = str(binary)
    return subprocess.run(
        [str(RUNNER), "--check-toolchain"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def verify() -> None:
    """Require the pinned version and reject a stale version."""
    with tempfile.TemporaryDirectory(prefix="usp-esphome-pin-") as tmp:
        directory = Path(tmp)
        good = run_check(fake_esphome(directory, "2026.10.2"))
        assert good.returncode == 0
        assert "REGRESSION_TOOLCHAIN=PASS" in good.stdout

        stale = run_check(fake_esphome(directory, "2026.9.1"))
        assert stale.returncode == 78
        assert "ESPHome version mismatch" in stale.stderr
        assert "2026.10.2" in stale.stderr
        assert "2026.9.1" in stale.stderr



def run_lvgl_check(binary: Path, lvgl_root: Path | None):
    """Check LVGL resolution without executing regression tests."""
    env = os.environ.copy()
    env["ESPHOME_BIN"] = str(binary)
    if lvgl_root is None:
        env.pop("USP_LVGL_ROOT", None)
    else:
        env["USP_LVGL_ROOT"] = str(lvgl_root)
    return subprocess.run(
        [str(RUNNER), "--check-lvgl-root"], env=env,
        capture_output=True, text=True, check=False, timeout=15,
    )


def write_lvgl_version(folder: Path, major: int, minor: int, patch: int):
    """Write a synthetic LVGL header/version fixture for preflight tests."""
    folder.mkdir(exist_ok=True)
    (folder / "lvgl.h").write_text("/* test-only LVGL header */\n")
    (folder / "lv_version.h").write_text(
        f"#define LVGL_VERSION_MAJOR {major}\n"
        f"#define LVGL_VERSION_MINOR {minor}\n"
        f"#define LVGL_VERSION_PATCH {patch}\n")


def verify_lvgl_root() -> None:
    """Accept one explicit root, reject invalid, and test cached auto pin."""
    with tempfile.TemporaryDirectory(prefix="usp-lvgl-pin-") as tmp:
        directory = Path(tmp)
        binary = fake_esphome(directory, "2026.10.2")
        lvgl = directory / "lvgl"
        write_lvgl_version(lvgl, 9, 5, 0)
        good = run_lvgl_check(binary, lvgl)
        assert good.returncode == 0
        assert "REGRESSION_LVGL_ROOT=PASS" in good.stdout
        bad = run_lvgl_check(binary, directory / "absent")
        assert bad.returncode == 78
        assert "invalid USP_LVGL_ROOT" in bad.stderr
        for version in ((9, 4, 0), (9, 5, 1), (10, 0, 0)):
            write_lvgl_version(lvgl, *version)
            rejected = run_lvgl_check(binary, lvgl)
            assert rejected.returncode == 78
            assert "LVGL 9.5.0" in rejected.stderr
        write_lvgl_version(lvgl, 9, 5, 0)
        with (lvgl / "lv_version.h").open("a") as stream:
            stream.write("#define LVGL_VERSION_MAJOR 10\n")
        duplicate = run_lvgl_check(binary, lvgl)
        assert duplicate.returncode == 78
        (lvgl / "lv_version.h").unlink()
        missing = run_lvgl_check(binary, lvgl)
        assert missing.returncode == 78
        cached = list((ROOT / "firmware/.esphome/.espressif").glob(
            "service_*/lvgl__lvgl_9.5.0_*/lvgl.h"))
        if len(cached) == 1:
            auto = run_lvgl_check(binary, None)
            assert auto.returncode == 0
            assert str(cached[0].parent) in auto.stdout


def main() -> None:
    """Run the portable regression-toolchain guard."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify()
    verify_lvgl_root()
    logger.info(
        "REGRESSION_TOOLCHAIN_GUARD=PASS good=2026.10.2 stale=2026.9.1"
    )


if __name__ == "__main__":
    main()
