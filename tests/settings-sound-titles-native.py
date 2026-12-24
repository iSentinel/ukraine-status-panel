#!/usr/bin/env python3
"""Guard localized interface/alarm sound headings on the source panel."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path.cwd() if Path("firmware").is_dir() else Path(__file__).resolve().parents[1]
STAGE = Path("/root/config/.firmware-staging/r43313-localized-sound-20261118")


def verify_binding(source: str) -> None:
    """Require source-only registration and a distinct interface title."""
    assert source.count("    - include/usp_settings_sound_titles.h") == 1
    old = "id(settings_sound_title), usp_settings_sections::name(lang, 3));"
    new = ("id(settings_sound_title), "
           "usp_settings_sound_titles::interface_title(lang));")
    assert old not in source
    assert source.count(new) == 1
    assert "id: alarms_sound_toggle" in source
    logger.info("R43313_SOUND_TITLE_BINDING=PASS separate_alarm_policy")


def native(header: Path, fixture: Path) -> None:
    """Compile original translation table with ASan and UBSan."""
    with TemporaryDirectory(prefix="usp-sound-titles-") as folder:
        out = Path(folder) / "native"
        cmd = [shutil.which("g++") or "g++", "-std=c++17", "-Wall",
               "-Wextra", "-Werror", "-fsanitize=address,undefined",
               "-fno-omit-frame-pointer", "-fno-pie", "-no-pie",
               "-I", str(header.parent), str(fixture), "-o", str(out)]
        subprocess.run(cmd, check=True)
        result = subprocess.run([str(out)], capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        logger.info("{}", result.stdout.strip())


def main() -> None:
    """Check source and tables; never contact the physical panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT /
                        "firmware/ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml")
    parser.add_argument("--header", type=Path, default=ROOT /
                        "include/usp_settings_sound_titles.h")
    parser.add_argument("--fixture", type=Path, default=ROOT /
                        "tests/settings-sound-titles-native.cpp")
    args = parser.parse_args()
    verify_binding(args.source.read_text())
    native(args.header, args.fixture)


if __name__ == "__main__":
    main()
