#!/usr/bin/env python3
"""Check common UI tokens against Neptun's previous visual palette."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = (Path.cwd() if Path("include/usp_alert_palette_0_115_114.h").is_file()
        else Path(__file__).resolve().parents[1])
STAGE = Path("/root/config/.firmware-staging/r43312-design-tokens-20261118")


def check_binding(helper: Path) -> None:
    """Guard base-profile compatibility and source-only selected border."""
    old = helper.read_text()
    assert '#include "usp_ui_design_tokens.h"' not in old
    for value in ("0xF5BE26", "0xDC3545", "0xA855F7",
                  "0xF97316", "0x34424E"):
        assert f"return {value};" in old
    source = (ROOT / "firmware/ukraine-status-panel-outage-redraw-"
              "r2-source-0.115.433-dev.yaml").read_text()
    assert "    - include/usp_ui_design_tokens.h" in source
    assert "usp_ui_design_tokens::WATCH_BORDER : slot.semantic" in source
    logger.info("R43312_PILOT_BINDING=PASS source_only legacy_safe")


def check_compile(header: Path, fixture: Path) -> None:
    """Compile native palette assertions with sanitizers."""
    with TemporaryDirectory(prefix="usp-ui-tokens-") as folder:
        target = Path(folder) / "tokens"
        args = [shutil.which("g++") or "g++", "-std=c++17",
                "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                "-fno-omit-frame-pointer", "-I", str(header.parent),
                "-I", str(ROOT / "include"), str(fixture), "-o", str(target)]
        subprocess.run(args, check=True)
        run = subprocess.run([str(target)], capture_output=True, text=True)
        if run.returncode:
            raise RuntimeError(run.stdout + run.stderr)
        logger.info("{}", run.stdout.strip())


def main() -> None:
    """Run tests without changing server files or firmware."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", type=Path, default=ROOT /
                        "include/usp_ui_design_tokens.h")
    parser.add_argument("--helper", type=Path, default=ROOT /
                        "include/usp_threat_icons_ui.h")
    parser.add_argument("--fixture", type=Path, default=ROOT /
                        "tests/ui-design-tokens-palette-native.cpp")
    opts = parser.parse_args()
    check_binding(opts.helper)
    check_compile(opts.header, opts.fixture)


if __name__ == "__main__":
    main()
