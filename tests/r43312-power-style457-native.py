#!/usr/bin/env python3
"""Test isolated Power quality palette .457 and reject visual-state regressions."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / ("firmware/ukraine-status-panel-power-view-"
                 "full-preview-0.115.456-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-power-style-"
                 "pilot-preview-0.115.457-dev.yaml")
PALETTE = ROOT / "include/usp_ui_power_quality_palette457.h"
HELPER = ROOT / "include/usp_power_atomic_text457.h"
FIXTURE = ROOT / "tests/r43312-power-quality457-native.cpp"
FORMATTER = ROOT / "tests/r43305-power-atomic-text456-native.cpp"
SHA = {
    PARENT: "feedcbe7ec1765d96dd0ce291b1a39b697fcdd7ff968aaf8c2009a9412398998",
    TARGET: "b3623a2f555d235003787edad2e655167ee13789211e796d9efaccee9a8d7d10",
    PALETTE: "a45278bdbfe194241fb3eecf4b1ea54a01b6a9dd9732d2f3186e9a8f84ac8aa5",
    HELPER: "787c9759538a48b9337b3ed3c385936f0ca57113c1acc1920cc10f905c49bb07",
}


def verify() -> None:
    """Require exact staged inputs and no edit to parent .456."""
    for path, expected in SHA.items():
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Unapproved staged style input drifted: " + str(path))
    spec = importlib.util.spec_from_file_location(
        "power_style457_deriver", ROOT / "scripts/derive-r43312-power-style457.py"
    )
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    if tool.derived() != TARGET.read_text():
        raise ValueError("Unexpected .457 source changes beyond style pilot")


def compile_test(folder: Path, src: Path) -> bool:
    """Build one disposable host executable with actual headers and sanitizers."""
    binary = folder / src.stem
    command = [
        shutil.which("g++") or "g++", "-std=c++17",
        "-Wall", "-Wextra", "-Werror", "-O1",
        "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
        "-I", str(folder), "-I", str(ROOT / "include"),
        str(src), "-o", str(binary),
    ]
    built = subprocess.run(command, capture_output=True, timeout=65)
    if built.returncode:
        return False
    result = subprocess.run([str(binary)], capture_output=True, timeout=15)
    return result.returncode == 0


def formatter_source(folder: Path) -> Path:
    """Reuse old three-language host assertions with the new helper namespace."""
    text = FORMATTER.read_text()
    if text.count("usp_power_atomic_text456") != 3:
        raise ValueError("Historic formatter test contract changed")
    code = text.replace("usp_power_atomic_text456", "usp_power_atomic_text457")
    target = folder / "formatter457.cpp"
    target.write_text(code)
    return target


def negative_cases() -> tuple:
    """Model wrong RGB and the three live/stale decision inversions."""
    return (
        ("palette", "0x90A4B8", "0x4ADE80"),
        ("palette", "0x4ADE80", "0xFACC15"),
        ("palette", "0xFACC15", "0x4ADE80"),
        ("helper", "!view.configured ? Quality::NOT_CONFIGURED",
         "view.configured ? Quality::NOT_CONFIGURED"),
        ("helper", "(view.timeline.valid && !view.stale && view.fetch_ok",
         "(true && !view.stale && view.fetch_ok"),
        ("helper", "(view.timeline.valid && !view.stale && view.fetch_ok",
         "(view.timeline.valid && true && view.fetch_ok"),
        ("helper", "(view.timeline.valid && !view.stale && view.fetch_ok",
         "(view.timeline.valid && !view.stale && true"),
    )


def negative() -> int:
    """Check every weakened semantic policy against the native RGB matrix."""
    count = 0
    with TemporaryDirectory(prefix="r43312-palette-mutations-") as name:
        root = Path(name)
        for number, (kind, before, after) in enumerate(negative_cases()):
            folder = root / str(number)
            folder.mkdir()
            palette = PALETTE.read_text()
            helper = HELPER.read_text()
            source = palette if kind == "palette" else helper
            if source.count(before) != 1:
                raise ValueError("Semantic color mutation anchor drifted")
            changed = source.replace(before, after)
            (folder / PALETTE.name).write_text(
                changed if kind == "palette" else palette)
            (folder / HELPER.name).write_text(
                changed if kind == "helper" else helper)
            if not compile_test(folder, FIXTURE):
                count += 1
    return count


def main() -> None:
    """Preserve exact RGB and UA/RU/EN without building or flashing ESP32."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify()
    with TemporaryDirectory(prefix="r43312-palette-valid-") as name:
        folder = Path(name)
        if not compile_test(folder, FIXTURE):
            raise ValueError("Original staged semantic colors failed")
        if not compile_test(folder, formatter_source(folder)):
            raise ValueError("Three-language Power formatter changed")
    rejected = negative()
    if rejected != 7:
        raise ValueError("Wrong Power quality color mutation was accepted")
    logger.info("R43312_POWER_STYLE457=SOURCE_HOST_PASS "
                "rgb_combinations=16 languages=3 mutations={} ota=0", rejected)


if __name__ == "__main__":
    main()
